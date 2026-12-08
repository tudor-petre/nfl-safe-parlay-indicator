"""NFL Safe Parlay Indicator — JSON API + the built web UI (web/dist). Read-only: never trades. Combos: only checks
and logs the legs the user ticked (never suggests or builds one).

    uv run python api.py        # builds the frontend if needed, then serves http://localhost:8000

Ported from the NBA app's api.py. Every number comes from the nfl_spi package; this file only serves
it. POST /api/boards starts a refresh that loads game by game in the background; the UI polls the
board summary and legs while it fills in. Re-scoring with other filters never refetches.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from nfl_spi import config
from nfl_spi.board import Board, build_board, filter_and_rank, skipped_summary
from nfl_spi.filters import add_flags, apply_filters, best_leg_per_game
import nfl_spi.combos as combos_mod  # COMBOS_DIR read at call time (tests point it at scratch files)
import nfl_spi.picks as picks_mod  # PICKS_PATH read at call time (tests point it at a scratch file)

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
KEEP_BOARDS = 6  # recent refreshes kept in memory (several tabs / weeks)
FLAGS = ("usage", "short_week", "blowout", "projection", "injury", "weather", "defense")
INJURY_CHOICES = ["Questionable", "Doubtful", "Out", "Reserve"]

app = FastAPI(title="NFL Safe Parlay Indicator", docs_url="/api/docs", openapi_url="/api/openapi.json")
_boards: "OrderedDict[str, Board]" = OrderedDict()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# --- helpers ---


def _records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-safe dicts (NaN -> null, timestamps -> ISO)."""
    return json.loads(df.to_json(orient="records", date_format="iso")) if len(df) else []


def _clean(o):
    """Plain dicts/lists -> JSON-safe: NaN -> null (CSV blanks load as NaN)."""
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return None if isinstance(o, float) and o != o else o


def _board(board_id: str) -> Board:
    if board_id not in _boards:
        raise HTTPException(404, "This refresh has expired; press Refresh.")
    return _boards[board_id]


class Params(BaseModel):
    """Everything the user can tune. Defaults come from nfl_spi.config."""

    k: float = config.PRIOR_WEIGHT
    m: float = config.PRIOR_MEAN
    tier: str = config.FEE_TIER
    nm_yds: int = config.NEAR_MISS["REC YDS"]  # near-miss tolerance: rush / rec / scrimmage yards
    nm_pass_yds: int = config.NEAR_MISS["PASS YDS"]
    nm_count: int = config.NEAR_MISS["REC"]  # completions, attempts, carries, receptions
    nm_td: int = config.NEAR_MISS["ANY TD"]  # TDs and interceptions
    min_streak: int = config.MIN_STREAK
    min_season: int = config.MIN_STREAK_SEASON
    max_price: float = config.MAX_PRICE
    min_hit_rate: float | None = None  # hits/games, 0-1; None = toggle off
    group: str = "All"  # the pill: All / PASS / RUSH / REC / TD
    stats: list[str] = list(config.STATS)
    date: str | None = None  # game day (New York date, YYYY-MM-DD); None = the whole week
    rank_by: str = "edge_adj"
    hide: list[str] = []  # usage, short_week, blowout, projection, injury, weather, defense
    usage_ratio: float = config.USAGE_MIN_RATIO
    short_days: int = config.SHORT_WEEK_DAYS
    blowout: float = config.BLOWOUT_WIN_PROB
    proj_yds: float = config.PROJECTION_MARGIN["REC YDS"]
    proj_count: float = config.PROJECTION_MARGIN["REC"]
    proj_td: float = config.PROJECTION_MARGIN["ANY TD"]
    inj: list[str] = list(config.INJURY_HIDE)
    game: str | None = None  # event slug, to show one game
    best: bool = False  # highlight best leg per game

    def near_miss(self) -> dict[str, int]:
        nm = {"PASS YDS": self.nm_pass_yds, "PASS TD": self.nm_td, "ANY TD": self.nm_td, "INT": self.nm_td}
        return {s: nm.get(s, self.nm_yds if s in config.YARD_STATS else self.nm_count) for s in config.STATS}

    def projection_margin(self) -> dict[str, float]:
        return {s: self.proj_yds if s in config.YARD_STATS else self.proj_td if s in config.TD_STATS
                else self.proj_count for s in config.STATS}


def params(
    k: float = config.PRIOR_WEIGHT, m: float = config.PRIOR_MEAN, tier: str = config.FEE_TIER,
    nm_yds: int = Params().nm_yds, nm_pass_yds: int = Params().nm_pass_yds, nm_count: int = Params().nm_count,
    nm_td: int = Params().nm_td, min_streak: int = config.MIN_STREAK, min_season: int = config.MIN_STREAK_SEASON,
    max_price: float = config.MAX_PRICE, min_hit_rate: float | None = None, group: str = "All", stats: Annotated[list[str] | None, Query()] = None,
    date: str | None = None, rank_by: str = "edge_adj",
    hide: Annotated[list[str], Query()] = [], usage_ratio: float = config.USAGE_MIN_RATIO,
    short_days: int = config.SHORT_WEEK_DAYS, blowout: float = config.BLOWOUT_WIN_PROB,
    proj_yds: float = Params().proj_yds, proj_count: float = Params().proj_count, proj_td: float = Params().proj_td,
    inj: Annotated[list[str] | None, Query()] = None, game: str | None = None, best: bool = False,
) -> Params:
    stats = list(config.STATS) if stats is None else stats
    if tier not in config.FEE_TIERS:
        raise HTTPException(422, f"unknown fee tier {tier!r}")
    if rank_by not in ("edge_adj", "edge_raw"):
        raise HTTPException(422, "rank_by must be edge_adj or edge_raw")
    if group != "All" and group not in config.STAT_GROUPS:
        raise HTTPException(422, f"group must be All or one of {list(config.STAT_GROUPS)}")
    if bad := (set(stats) - set(config.STATS)) | (set(hide) - set(FLAGS)):
        raise HTTPException(422, f"unknown stats or filters: {sorted(bad)}")
    if min_hit_rate is not None and not 0 <= min_hit_rate <= 1:
        raise HTTPException(422, "min_hit_rate must be between 0 and 1")
    if date is not None:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(422, f"date must be YYYY-MM-DD, got {date!r}")
    return Params(k=k, m=m, tier=tier, nm_yds=nm_yds, nm_pass_yds=nm_pass_yds, nm_count=nm_count, nm_td=nm_td,
                  min_streak=min_streak, min_season=min_season, max_price=max_price, min_hit_rate=min_hit_rate,
                  group=group, stats=stats,
                  date=date, rank_by=rank_by, hide=hide, usage_ratio=usage_ratio, short_days=short_days,
                  blowout=blowout, proj_yds=proj_yds, proj_count=proj_count, proj_td=proj_td,
                  inj=list(config.INJURY_HIDE) if inj is None else inj, game=game, best=best)


P = Annotated[Params, Depends(params)]


def _flagged(b: Board, p: Params) -> pd.DataFrame:
    df = b.score(k=p.k, m=p.m, theta=config.FEE_TIERS[p.tier], near_miss=p.near_miss())
    if not len(df):
        return df
    return add_flags(df, games=b.games, usage_min_ratio=p.usage_ratio, short_week_days=p.short_days,
                     blowout_threshold=p.blowout, projection_margin=p.projection_margin(), injury_hide=p.inj,
                     weather=b.weather, defense=b.defense)


def _last10(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(last10=[[bool(x >= ln) for x in xs[:10]] for xs, ln in zip(df.recent, df.line)],
                     last10_seasons=[s[:10] for s in df.recent_seasons])


def scored(b: Board, p: Params) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(every leg passing the filters, the legs shown for the pill / game selection), priced at the event's best ask."""
    df = _flagged(b, p)
    if not len(df):
        return df, df
    ranked = apply_filters(filter_and_rank(df, min_streak=p.min_streak, min_season=p.min_season, max_price=p.max_price,
                                           stats=p.stats, date=p.date, rank_by=p.rank_by,
                                           min_hit_rate=p.min_hit_rate), p.hide).reset_index(drop=True)
    if not len(ranked):
        return ranked, ranked
    ranked = _last10(ranked)
    shown = ranked if p.group == "All" else ranked[ranked.stat.isin(config.STAT_GROUPS[p.group])]
    if p.game:
        shown = shown[shown.game_id == p.game]
    shown = shown.reset_index(drop=True)
    shown = shown.assign(best=best_leg_per_game(shown, p.rank_by) if p.best else False)
    return ranked, shown


LEG_FIELDS = ["player", "team", "opponent", "statz_team", "kickoff", "date", "game_id", "stat", "line", "ask", "bid",
              "spread", "fee", "cost", "edge_adj", "edge_raw", "p_adj", "p_raw", "streak", "streak_season", "streak_label",
              "hits", "games", "games_missed", "hit_rate", "comfort", "min_margin", "avg_margin", "near_misses", "std",
              "usage_ratio", "injury", "injury_reserve", "injury_note", "projection", "proj_margin", "flag_text",
              "flag_usage", "flag_short_week", "flag_blowout", "flag_projection", "flag_injury", "flag_weather",
              "weather_roof", "weather_wind", "weather_precip", "weather_snow", "weather_temp", "weather_error",
              "flag_defense", "def_stat", "def_rank", "def_value", "def_avg", "def_tied", "def_games", "def_name",
              "team_mismatch",
              "match_method", "dnp_rule", "market_url", "market_slug", "last10", "last10_seasons"]


def _legs(df: pd.DataFrame) -> list[dict]:
    cols = [c for c in LEG_FIELDS + ["best"] if c in df.columns]
    return _records(df[cols]) if len(df) else []


def _row(b: Board, p: Params, slug: str) -> pd.Series:
    """One leg as scored now, whether or not it passes the filters."""
    df = _flagged(b, p)
    hit = df[df.market_slug == slug] if len(df) else df
    if not len(hit):
        raise HTTPException(404, f"no leg {slug} in this refresh")
    return _last10(hit).iloc[0]


# --- endpoints ---


@app.get("/api/config")
def get_config():
    return {"stats": list(config.STATS), "groups": config.STAT_GROUPS,
            "fee_tiers": config.FEE_TIERS, "defaults": Params().model_dump(), "filters": list(FLAGS),
            "injury_choices": INJURY_CHOICES}


class NewBoard(BaseModel):
    week: int | None = None  # None: Statz's upcoming week


@app.post("/api/boards")
def new_board(req: NewBoard):
    """A fresh refresh for one week. Returns at once; games load in the background (poll the summary)."""
    for old in _boards.values():  # one rate limit for everyone: only the newest refresh loads
        old.stop()
    b = build_board(req.week)
    board_id = uuid.uuid4().hex[:12]
    _boards[board_id] = b
    while len(_boards) > KEEP_BOARDS:
        _boards.popitem(last=False)
    return board_summary(board_id)


@app.get("/api/boards/{board_id}")
def board_summary(board_id: str):
    b = _board(board_id)
    with b._lock:
        matches, unmatched_list, skipped = list(b.matches), list(b.unmatched), list(b.skipped)
        errors, prop_count = dict(b.errors), b.prop_count
    unmatched: dict[tuple, int] = {}
    for u in unmatched_list:
        key = (u.prop.player_name, u.prop.team, u.reason)
        unmatched[key] = unmatched.get(key, 0) + 1
    slug_by_teams = {frozenset((a, h)): s for s, (a, h, _) in b.event_games.items()}
    games = []
    for g in b.games or []:
        slug = slug_by_teams.get(frozenset((g.away.abbr, g.home.abbr)))
        status = (b.game_status.get(slug, "queued") if slug
                  else "final" if g.final else "started or no props listed")
        games.append({"slug": slug, "away": g.away.model_dump(), "home": g.home.model_dump(),
                      "kickoff": g.kickoff.isoformat() if g.kickoff else None, "final": g.final, "status": status,
                      "props": sum(1 for mt in matches if mt.prop.game_id == slug) if slug else 0})
    games.sort(key=lambda g: (g["kickoff"] is None, g["kickoff"] or ""))
    return {
        "id": board_id, "week": b.week, "fetched_at": b.fetched_at.isoformat(), "done": b.done,
        "sources": b.sources, "statz_errors": errors, "prop_count": prop_count, "matched": len(matches),
        "games": games, "games_known": b.games is not None,
        "skipped": skipped_summary(skipped), "skipped_count": len(skipped),
        "unmatched": [{"player": n, "team": t, "reason": r, "props": c} for (n, t, r), c in unmatched.items()],
    }


@app.get("/api/boards/{board_id}/legs")
def legs(board_id: str, p: P):
    b = _board(board_id)
    ranked, shown = scored(b, p)
    # Featured: best leg that isn't Out and has a positive edge. Picked once the board has finished
    # loading, so it can't change under the user.
    top = ranked[(ranked.injury != "Out") & (pd.to_numeric(ranked[p.rank_by]) > 0)] if len(ranked) else ranked
    return {"total_matched": len(b.matches), "passing": len(ranked), "legs": _legs(shown),
            "featured": (_legs(top.head(1)) or [None])[0] if b.done else None, "loading": not b.done}


@app.get("/api/boards/{board_id}/legs/{slug}")
def leg_detail(board_id: str, slug: str, p: P):
    b = _board(board_id)
    r = _row(b, p, slug)
    b.ensure_book(slug)  # order depth, read once per refresh, only for legs opened here
    games = [{"date": d.isoformat(), "season": s, "value": v, "usage": u, "hit": bool(v >= int(r.line))}
             for d, s, v, u in zip(r.recent_dates, r.recent_seasons, r.recent, r.recent_usage)]
    book, leg = b.books[slug], _legs(pd.DataFrame([r]))[0]
    if isinstance(book, str):  # shown as an error in the panel; never invented
        return {"leg": leg, "games": games, "rules_text": r.rules_text, "depth": None, "depth_error": book}
    return {"leg": leg, "games": games, "rules_text": r.rules_text,
            "depth": {"asks": book["asks"][:8], "bids": book["bids"][:8]}, "depth_error": None}


def _now() -> datetime.datetime:  # one clock for the logs, so tests can pin it
    return datetime.datetime.now(datetime.timezone.utc)


# --- combos: the pre-bet checker and the log of combos already placed (only legs the user ticked) ---


class ManualRef(BaseModel):
    player: str
    stat: str
    line: int
    date: datetime.date
    statz_slug: str | None = None  # when the name matches several Statz players


class LegRef(BaseModel):
    """A ticked board leg (board_id + slug) or a manual leg."""
    board_id: str | None = None
    slug: str | None = None
    manual: ManualRef | None = None


def _manual(m: ManualRef, p: Params) -> dict:
    try:
        return combos_mod.resolve_manual_leg(m.player, m.stat, m.line, m.date, m.statz_slug, _now(),
                                             theta=config.FEE_TIERS[p.tier])
    except combos_mod.ManualLegError as e:
        raise HTTPException(422, str(e))


def _frozen(ref: LegRef, p: Params) -> tuple[dict, str]:
    """The leg as it is right now, read server-side (never from the browser), and its source."""
    if ref.manual:
        return _manual(ref.manual, p), "manual"
    if not (ref.board_id and ref.slug):
        raise HTTPException(422, "a leg is a board leg (board_id + slug) or a manual leg")
    r = _row(_board(ref.board_id), p, ref.slug)
    return {**r.to_dict(), "kickoff": r.kickoff.isoformat()}, "board"


@app.post("/api/manual-leg")
def manual_leg(m: ManualRef, p: P):
    """Resolve a manual leg (Statz player and game, Polymarket market, p before kickoff) for the checker or the form."""
    return _clean(_manual(m, p))


class CheckReq(BaseModel):
    legs: list[dict]  # p_adj, player, team, opponent, and game_date / date / kickoff: the legs the user ticked
    multiplier: float | None = None


@app.post("/api/check")
def check(req: CheckReq):
    """Pre-bet checker: P(all hit), fair multiplier, EV per $1 and the correlation notes for exactly these legs."""
    if len(req.legs) < 2:
        raise HTTPException(422, "tick at least 2 legs")
    return combos_mod.check(req.legs, req.multiplier)


class NewCombo(BaseModel):
    legs: list[LegRef]
    cost: float
    multiplier: float
    placed_at: datetime.datetime | None = None
    note: str = ""


@app.post("/api/combos")
def log_combo(req: NewCombo, p: P):
    legs = [_frozen(ref, p) for ref in req.legs]
    try:
        cid = combos_mod.add_combo(legs, req.cost, req.multiplier, req.placed_at or _now(), now=_now(), note=req.note)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"combo_id": cid, "message": f"Logged a {len(legs)}-leg combo: ${req.cost:.2f} at {req.multiplier:g}x"}


class ComboEdit(BaseModel):
    cost: float | None = None
    multiplier: float | None = None
    note: str | None = None


def _edit(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\""))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@app.patch("/api/combos/{combo_id}")
def edit_combo(combo_id: str, req: ComboEdit):
    return _edit(combos_mod.edit_combo, combo_id, cost=req.cost, multiplier=req.multiplier, note=req.note, now=_now())


@app.delete("/api/combos/{combo_id}")
def delete_combo(combo_id: str):
    return _edit(combos_mod.delete_combo, combo_id, now=_now())


@app.delete("/api/combos/{combo_id}/legs/{leg_no}")
def remove_leg(combo_id: str, leg_no: int):
    return _edit(combos_mod.remove_leg, combo_id, leg_no, now=_now())


@app.post("/api/combos/{combo_id}/legs")
def add_leg(combo_id: str, ref: LegRef, p: P):
    leg, source = _frozen(ref, p)
    return _edit(combos_mod.add_leg, combo_id, leg, source, now=_now())


class Lfmp(BaseModel):
    lfmp: float | None  # the void leg's last fair market price, 0..1; null clears it


@app.put("/api/combos/{combo_id}/legs/{leg_no}/lfmp")
def set_lfmp(combo_id: str, leg_no: int, req: Lfmp):
    return _edit(combos_mod.set_lfmp, combo_id, leg_no, req.lfmp, now=_now())


class ManualSettle(BaseModel):
    result: str  # hit / miss / void
    price: float | None = None  # void at this price; none = refunded


def _check_settle(req: ManualSettle) -> None:
    if req.result not in (picks_mod.HIT, picks_mod.MISS, picks_mod.VOID):
        raise HTTPException(422, "result must be hit, miss or void")
    if req.price is not None and not 0 <= req.price <= 1:
        raise HTTPException(422, "price must be between 0 and 1")


@app.post("/api/combos/{combo_id}/legs/{leg_no}/settle")
def settle_combo_leg(combo_id: str, leg_no: int, req: ManualSettle):
    """By hand, for a leg Polymarket and Statz can't settle (a Statz blank, a manual leg without a market)."""
    _check_settle(req)
    return _edit(combos_mod.settle_leg_by_hand, combo_id, leg_no, req.result, req.price, now=_now())


@app.post("/api/settle")
def settle():
    """Settle combo legs and old single picks whose game has kicked off (Polymarket first, then Statz)."""
    n_combo, err_combo = combos_mod.settle_pending(_now())
    n_single, err_single = picks_mod.settle_pending(picks_mod.PICKS_PATH, _now())
    return {"settled": n_combo + n_single, "errors": {**err_single, **err_combo}}


@app.post("/api/picks/{market_slug}/settle")
def settle_by_hand(market_slug: str, req: ManualSettle):
    """An old single pick (history), by hand."""
    _check_settle(req)
    try:
        picks_mod.settle_by_hand(market_slug, req.result, req.price, picks_mod.PICKS_PATH, _now())
    except KeyError:
        raise HTTPException(404, f"no pick for market {market_slug}")
    return {"ok": True}


@app.get("/api/results")
def results(source: str = "all"):
    if source not in ("all", "combo", "single"):
        raise HTTPException(422, "source must be all, combo or single")
    combos, legs = combos_mod.load()
    single = picks_mod.load_picks(picks_mod.PICKS_PATH)
    cal = {c: _records(combos_mod.leg_calibration(legs, single, c, source).astype({"bucket": str})) for c in ("p_adj", "p_raw")}
    return {
        "paths": {"combos": str(combos_mod.combos_path()), "legs": str(combos_mod.legs_path()),
                  "single": str(picks_mod.PICKS_PATH)},
        "summary": combos_mod.summary(combos) if len(combos) else None,
        "combos": _clean(combos_mod.view(combos, legs)),
        "calibration": cal, "source": source,
        "single": {"summary": picks_mod.summary(single), "picks": _records(single.sort_values("logged_at", ascending=False))}
        if len(single) else None,
    }


if (WEB / "dist").exists():  # mounted last so /api routes win
    app.mount("/", StaticFiles(directory=WEB / "dist", html=True), name="web")


def _build_frontend() -> None:
    """npm install (first run) and build when web/src or index.html is newer than web/dist."""
    npm = shutil.which("npm")  # on Windows this finds npm.cmd, which a bare "npm" can't run
    if npm is None:
        sys.exit("npm not found: install Node.js 22 or newer (README, setup step 2), then open a new terminal.")
    index = WEB / "dist" / "index.html"
    if not (WEB / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=WEB, check=True)
    sources = [*(WEB / "src").rglob("*"), *(WEB / "public").rglob("*"), WEB / "index.html"]
    newest = max(f.stat().st_mtime for f in sources if f.is_file())
    if not index.exists() or index.stat().st_mtime < newest:
        subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


if __name__ == "__main__":
    import logging

    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request drowns the gateway log
    if "--no-build" not in sys.argv:
        _build_frontend()
    port = int(os.environ.get("PORT", 8000))
    print(f"NFL Safe Parlay Indicator on http://localhost:{port}")
    uvicorn.run("api:app", host="127.0.0.1", port=port)
