"""NFL Safe Parlay Indicator — JSON API + the built web UI (web/dist). Read-only: never trades, never builds combos.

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
from nfl_spi.board import Board, build_board, filter_and_rank, skipped_summary, with_fills
from nfl_spi.filters import add_flags, apply_filters, best_leg_per_game
import nfl_spi.picks as picks_mod  # PICKS_PATH read at call time (tests point it at a scratch file)

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
KEEP_BOARDS = 6  # recent refreshes kept in memory (several tabs / weeks)
LEGS_WAIT = 1.0  # seconds a legs request waits for pricing before answering with what's priced so far
FLAGS = ("usage", "short_week", "blowout", "projection", "injury")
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
    group: str = "All"  # the pill: All / PASS / RUSH / REC / TD
    stats: list[str] = list(config.STATS)
    date: str | None = None  # game day (New York date, YYYY-MM-DD); None = the whole week
    rank_by: str = "edge_adj"
    hide: list[str] = []  # usage, short_week, blowout, projection, injury
    usage_ratio: float = config.USAGE_MIN_RATIO
    short_days: int = config.SHORT_WEEK_DAYS
    blowout: float = config.BLOWOUT_WIN_PROB
    proj_yds: float = config.PROJECTION_MARGIN["REC YDS"]
    proj_count: float = config.PROJECTION_MARGIN["REC"]
    proj_td: float = config.PROJECTION_MARGIN["ANY TD"]
    inj: list[str] = list(config.INJURY_HIDE)
    game: str | None = None  # event slug, to show one game
    best: bool = False  # highlight best leg per game
    stake: float = config.STAKE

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
    max_price: float = config.MAX_PRICE, group: str = "All", stats: Annotated[list[str] | None, Query()] = None,
    date: str | None = None, rank_by: str = "edge_adj",
    hide: Annotated[list[str], Query()] = [], usage_ratio: float = config.USAGE_MIN_RATIO,
    short_days: int = config.SHORT_WEEK_DAYS, blowout: float = config.BLOWOUT_WIN_PROB,
    proj_yds: float = Params().proj_yds, proj_count: float = Params().proj_count, proj_td: float = Params().proj_td,
    inj: Annotated[list[str] | None, Query()] = None, game: str | None = None, best: bool = False,
    stake: float = config.STAKE,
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
    if date is not None:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(422, f"date must be YYYY-MM-DD, got {date!r}")
    return Params(k=k, m=m, tier=tier, nm_yds=nm_yds, nm_pass_yds=nm_pass_yds, nm_count=nm_count, nm_td=nm_td,
                  min_streak=min_streak, min_season=min_season, max_price=max_price, group=group, stats=stats,
                  date=date, rank_by=rank_by, hide=hide, usage_ratio=usage_ratio, short_days=short_days,
                  blowout=blowout, proj_yds=proj_yds, proj_count=proj_count, proj_td=proj_td,
                  inj=list(config.INJURY_HIDE) if inj is None else inj, game=game, best=best, stake=stake)


P = Annotated[Params, Depends(params)]


def _flagged(b: Board, p: Params) -> pd.DataFrame:
    df = b.score(k=p.k, m=p.m, theta=config.FEE_TIERS[p.tier], near_miss=p.near_miss())
    if not len(df):
        return df
    return add_flags(df, games=b.games, usage_min_ratio=p.usage_ratio, short_week_days=p.short_days,
                     blowout_threshold=p.blowout, projection_margin=p.projection_margin(), injury_hide=p.inj)


def _last10(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(last10=[[bool(x >= ln) for x in xs[:10]] for xs, ln in zip(df.recent, df.line)],
                     last10_seasons=[s[:10] for s in df.recent_seasons])


def scored(b: Board, p: Params, wait: float = 0.0) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(every leg passing the filters, the legs shown for the pill / game selection, pricing progress).

    Legs are ranked at the event's best ask; their order books are queued strongest first and read in
    the background, and each leg moves to its book fill once read. `wait`: seconds to wait for books."""
    df = _flagged(b, p)
    if not len(df):
        return df, df, {"done": 0, "total": 0}
    ranked = apply_filters(filter_and_rank(df, min_streak=p.min_streak, min_season=p.min_season, max_price=p.max_price,
                                           stats=p.stats, date=p.date, rank_by=p.rank_by), p.hide).reset_index(drop=True)
    b.price(ranked.market_slug, wait=wait)
    pricing = {"done": int(ranked.market_slug.isin(b.books).sum()), "total": len(ranked), "pending": b.pricing_pending}
    if not len(ranked):
        return ranked, ranked, pricing
    ranked = _last10(with_fills(ranked, b.books, stake=p.stake, theta=config.FEE_TIERS[p.tier], rank_by=p.rank_by))
    shown = ranked if p.group == "All" else ranked[ranked.stat.isin(config.STAT_GROUPS[p.group])]
    if p.game:
        shown = shown[shown.game_id == p.game]
    shown = shown.reset_index(drop=True)
    shown = shown.assign(best=best_leg_per_game(shown, p.rank_by) if p.best else False)
    return ranked, shown, pricing


LEG_FIELDS = ["player", "team", "opponent", "statz_team", "kickoff", "date", "game_id", "stat", "line", "ask", "bid",
              "spread", "price_source", "fill_price", "fill_contracts", "fillable", "thin", "book_error", "unpriced",
              "fee", "cost", "edge_adj", "edge_raw", "p_adj", "p_raw", "streak", "streak_season", "streak_label",
              "hits", "games", "games_missed", "hit_rate", "comfort", "min_margin", "avg_margin", "near_misses", "std",
              "usage_ratio", "injury", "injury_reserve", "injury_note", "projection", "proj_margin", "flag_text",
              "flag_usage", "flag_short_week", "flag_blowout", "flag_projection", "flag_injury", "team_mismatch",
              "match_method", "dnp_rule", "market_url", "market_slug", "last10", "last10_seasons"]


def _legs(df: pd.DataFrame) -> list[dict]:
    cols = [c for c in LEG_FIELDS + ["best"] if c in df.columns]
    return _records(df[cols]) if len(df) else []


def _row(b: Board, p: Params, slug: str) -> pd.Series:
    """One leg, priced from its order book (read now if needed), whether or not it passes the filters."""
    b.ensure_book(slug)
    df = _flagged(b, p)
    hit = df[df.market_slug == slug] if len(df) else df
    if not len(hit):
        raise HTTPException(404, f"no leg {slug} in this refresh")
    return _last10(with_fills(hit, b.books, stake=p.stake, theta=config.FEE_TIERS[p.tier], rank_by=p.rank_by)).iloc[0]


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
    for old in _boards.values():  # one rate limit for everyone: only the newest refresh loads and prices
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
    ranked, shown, pricing = scored(b, p, wait=LEGS_WAIT)
    # Featured: best leg that isn't Out, has a book-confirmed price and a positive edge. Picked once the
    # board has finished loading and no queued book is left, so it can't change under the user.
    settled = b.done and pricing["pending"] == 0
    top = (ranked[(ranked.injury != "Out") & (ranked.price_source == "book") & (pd.to_numeric(ranked[p.rank_by]) > 0)]
           if len(ranked) else ranked)
    return {"total_matched": len(b.matches), "passing": len(ranked), "legs": _legs(shown),
            "featured": (_legs(top.head(1)) or [None])[0] if settled else None, "pricing": pricing,
            "loading": not b.done}


@app.get("/api/boards/{board_id}/legs/{slug}")
def leg_detail(board_id: str, slug: str, p: P):
    b = _board(board_id)
    r = _row(b, p, slug)
    games = [{"date": d.isoformat(), "season": s, "value": v, "usage": u, "hit": bool(v >= int(r.line))}
             for d, s, v, u in zip(r.recent_dates, r.recent_seasons, r.recent, r.recent_usage)]
    book, leg = b.books[slug], _legs(pd.DataFrame([r]))[0]
    if isinstance(book, str):  # shown as an error in the panel; never invented
        return {"leg": leg, "games": games, "rules_text": r.rules_text, "depth": None, "depth_error": book}
    return {"leg": leg, "games": games, "rules_text": r.rules_text,
            "depth": {"asks": book["asks"][:8], "bids": book["bids"][:8]}, "depth_error": None}


def _now() -> datetime.datetime:  # one clock for the pick log, so tests can pin it
    return datetime.datetime.now(datetime.timezone.utc)


@app.post("/api/boards/{board_id}/legs/{slug}/pick")
def log_pick(board_id: str, slug: str, p: P):
    """Freeze this leg into the pick log exactly as the leg detail shows it (book fill if read)."""
    r = _row(_board(board_id), p, slug)
    now = _now()
    if r.kickoff <= now:
        raise HTTPException(409, "This game has already kicked off; picks are logged before kickoff only.")
    logged = picks_mod.append_pick(picks_mod.new_pick(r, now), picks_mod.PICKS_PATH)
    return {"logged": logged, "message": f"Logged {r.player} {r.stat} {r.line}+ at {r.cost:.3f} ({r.price_source} price)"
            if logged else "Already in the pick log"}


@app.post("/api/settle")
def settle():
    """Settle pending picks whose game has kicked off (Polymarket first, then Statz)."""
    settled, errors = picks_mod.settle_pending(picks_mod.PICKS_PATH, _now())
    return {"settled": settled, "errors": errors}


class ManualSettle(BaseModel):
    result: str  # hit / miss / void
    price: float | None = None  # void at this price; none = refunded


@app.post("/api/picks/{market_slug}/settle")
def settle_by_hand(market_slug: str, req: ManualSettle):
    if req.result not in (picks_mod.HIT, picks_mod.MISS, picks_mod.VOID):
        raise HTTPException(422, "result must be hit, miss or void")
    if req.price is not None and not 0 <= req.price <= 1:
        raise HTTPException(422, "price must be between 0 and 1")
    try:
        picks_mod.settle_by_hand(market_slug, req.result, req.price, picks_mod.PICKS_PATH, _now())
    except KeyError:
        raise HTTPException(404, f"no pick for market {market_slug}")
    return {"ok": True}


@app.get("/api/results")
def results():
    df = picks_mod.load_picks(picks_mod.PICKS_PATH)
    if df.empty:
        return {"path": str(picks_mod.PICKS_PATH), "summary": None, "calibration": None, "picks": []}
    return {"path": str(picks_mod.PICKS_PATH), "summary": picks_mod.summary(df),
            "calibration": {c: _records(picks_mod.calibration(df, c).astype({"bucket": str})) for c in ("p_adj", "p_raw")},
            "picks": _records(df.sort_values("logged_at", ascending=False))}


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
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request drowns the pricing log
    if "--no-build" not in sys.argv:
        _build_frontend()
    port = int(os.environ.get("PORT", 8000))
    print(f"NFL Safe Parlay Indicator on http://localhost:{port}")
    uvicorn.run("api:app", host="127.0.0.1", port=port)
