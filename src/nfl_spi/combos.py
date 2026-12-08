"""Combos the user placed himself: a pre-bet checker, the combo log, and combo settlement. SPEC.md "Combos".
Ported from the NBA app's src/spi/combos.py.

Never suggests, ranks or picks combos: every function here works on legs the user chose.

Payout rule (Polymarket US Combos FAQ, docs/DATA_SOURCES.md): payout = cost x multiplier x the value of
every leg, where a hit = 1, a miss = 0 and a void leg = its last fair market price (LFMP). In the NFL a
leg is void when the player takes no snap (inactive) or the game is postponed more than 48 h. So one
miss -> 0, and a void leg's LFMP must be confirmed by the user before a combo with a void leg and no
miss settles; until then it "needs review". Polymarket's own resolved price for the leg's market is
kept as `settlement_px` and offered as the suggestion (no NFL void has been seen yet).

NFL differences from the NBA app: p for a manual leg comes from the team grids (no game logs); a
manual leg's game is found by Statz week, and its market is looked up in the Polymarket event so it
settles from Polymarket like a board leg; same-game legs are labelled rough (QB and WR legs move
together), and two legs on one player are called out on their own.

Files: data/combos.csv (one row per combo) + data/combo_legs.csv (one row per leg, joined on combo_id).
"""

import asyncio
import math
import os
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from nfl_spi import config, picks
from nfl_spi.analytics import history, prop_metrics, season_of
from nfl_spi.filters import ET
from nfl_spi.matching import normalize
from nfl_spi.models import Game, Injury, StatzPlayer, TeamGrid
from nfl_spi.picks import MISS, PENDING, VOID
from nfl_spi.sources.polymarket_us import DNP_LFMP, MARKET_TYPE_TO_STAT, TEAM_FIX, _quote, value_needed

_DATA = Path(__file__).resolve().parents[2] / "data"
# NFL_SPI_COMBOS_DIR lets a test session use scratch files instead of the real ones.
COMBOS_DIR = Path(os.environ.get("NFL_SPI_COMBOS_DIR") or _DATA)

WON, LOST, REVIEW, LFMP_SETTLED = "won", "lost", "needs review", "settled (LFMP)"
DONE = (WON, LOST, LFMP_SETTLED)

COMBO_COLS = ["combo_id", "placed_at", "cost", "multiplier", "status", "payout", "pnl", "settled_at", "note"]
COMBO_NUM = ["cost", "multiplier", "payout", "pnl"]
LEG_INFO = [c for c in picks.LOGGED if c not in ("logged_at", "price_source", "fill_price")]  # the leg as logged
LEG_COLS = ["combo_id", "leg_no", "source", *LEG_INFO, *picks.SETTLED, "settlement_px", "lfmp",
            "opp_def_stat", "opp_def_rank"]  # older rows load with these empty (no backfill)
LEG_NUM = [c for c in picks.NUMERIC if c in LEG_COLS] + ["leg_no", "settlement_px", "lfmp", "opp_def_rank"]


# --- checker and fair multiplier (pure) ---


def game_date(leg: Mapping) -> str:
    """The game day (New York) of a leg: game_date (logged / manual legs), date (board rows), else kickoff."""
    for k in ("game_date", "date"):
        if leg.get(k):
            return str(leg[k])
    ko = leg["kickoff"]
    ko = datetime.fromisoformat(ko) if isinstance(ko, str) else ko
    return ko.astimezone(ET).date().isoformat()


def game_key(leg: Mapping) -> str:
    """Same game = same day and same two teams (Statz codes on board and manual legs alike)."""
    return f"{game_date(leg)}:{'-'.join(sorted((leg['team'], leg['opponent'])))}"


def same_game(legs: Iterable[Mapping]) -> list[str]:
    """Game keys holding two or more of the legs (their results are correlated)."""
    return sorted(k for k, n in Counter(game_key(l) for l in legs).items() if n > 1)


def same_player(legs: Iterable[Mapping]) -> list[str]:
    """Players with two or more of the legs (e.g. REC and REC YDS): the most correlated case."""
    return sorted(k for k, n in Counter(l["player"] for l in legs).items() if n > 1)


def _p(x) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def p_all(legs: Iterable[Mapping]) -> float | None:
    """P(every leg hits) = product of p_adj, treating legs as independent. None if any leg has no p_adj."""
    ps = [_p(l.get("p_adj")) for l in legs]
    return None if not ps or any(p is None for p in ps) else math.prod(ps)


def fair_multiplier(legs: Iterable[Mapping]) -> float | None:
    """1 / P(all hit): the payout multiplier at which the combo is break-even. None if P is unknown or 0."""
    p = p_all(legs)
    return 1 / p if p else None


def check(legs: list[Mapping], multiplier: float | None) -> dict:
    """The pre-bet checker for the legs the user ticked: P(all hit), fair multiplier, EV per $1.
    `rough`: legs share a game, so the independence assumption behind the product doesn't hold."""
    p, games = p_all(legs), same_game(legs)
    return {"p_all": p, "fair_multiplier": fair_multiplier(legs),
            "ev_per_dollar": p * multiplier - 1 if p is not None and multiplier else None,
            "same_game": games, "same_player": same_player(legs), "rough": bool(games),
            "missing_p": sum(_p(l.get("p_adj")) is None for l in legs)}


# --- settlement (pure) ---


def outcome(cost: float, multiplier: float, legs: list[Mapping]) -> dict:
    """Combo status, payout and P&L from its legs' statuses (and a void leg's confirmed `lfmp`)."""
    statuses = [l["status"] for l in legs]
    if MISS in statuses:
        return {"status": LOST, "payout": 0.0, "pnl": -cost}
    if not legs or PENDING in statuses:
        return {"status": PENDING, "payout": None, "pnl": None}
    voids = [l for l in legs if l["status"] == VOID]
    if not voids:
        return {"status": WON, "payout": cost * multiplier, "pnl": cost * multiplier - cost}
    lfmps = [_p(l.get("lfmp")) for l in voids]
    if any(x is None for x in lfmps):
        return {"status": REVIEW, "payout": None, "pnl": None}
    payout = cost * multiplier * math.prod(lfmps)
    return {"status": LFMP_SETTLED, "payout": payout, "pnl": payout - cost}


def rescore(combos: pd.DataFrame, legs: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Recompute every combo's status, payout and P&L from its legs (after settlement or an edit)."""
    combos = combos.copy()
    for i, c in combos.iterrows():
        out = outcome(float(c.cost), float(c.multiplier), legs[legs.combo_id == c.combo_id].to_dict("records"))
        if out["status"] != c.status:
            out["settled_at"] = now.isoformat() if out["status"] in DONE else None
        for k, v in out.items():
            combos.loc[i, k] = v
    return combos


def summary(combos: pd.DataFrame) -> dict:
    """Record and money over settled combos (won, lost, settled at LFMP); review and pending counted apart."""
    done = combos[combos.status.isin(DONE)]
    cost, payout = float(done.cost.sum()), float(done.payout.sum())
    return {"won": int((combos.status == WON).sum()), "lost": int((combos.status == LOST).sum()),
            "lfmp": int((combos.status == LFMP_SETTLED).sum()), "review": int((combos.status == REVIEW).sum()),
            "pending": int((combos.status == PENDING).sum()), "cost": cost, "payout": payout,
            "pnl": payout - cost, "roi": (payout - cost) / cost if cost else None}


def all_legs(legs: pd.DataFrame, single: pd.DataFrame) -> pd.DataFrame:
    """Every leg ever logged, for calibration: combo legs and old single picks, with a `source` column."""
    cols = ["source", "status", "p_raw", "p_adj"]
    parts = [df.assign(source=src)[cols] for df, src in ((legs, "combo"), (single, "single")) if len(df)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)


def leg_calibration(legs: pd.DataFrame, single: pd.DataFrame, col: str, source: str = "all") -> pd.DataFrame:
    """picks.calibration over combo legs + single picks; `source` = all / combo / single."""
    df = all_legs(legs, single)
    return picks.calibration(df if source == "all" else df[df.source == source], col)


def view(combos: pd.DataFrame, legs: pd.DataFrame) -> list[dict]:
    """Each combo (newest placed first) with its legs, fair multiplier, P(all hit), correlation notes and,
    while pending, the last game day it waits on."""
    out = []
    for _, c in combos.sort_values("placed_at", ascending=False).iterrows():
        mine = legs[legs.combo_id == c.combo_id].sort_values("leg_no").to_dict("records")
        waiting = [l["game_date"] for l in mine if l["status"] == PENDING]
        out.append({**c.to_dict(), "legs": mine, "p_all": p_all(mine), "fair_multiplier": fair_multiplier(mine),
                    "same_game": same_game(mine), "same_player": same_player(mine),
                    "waiting_on": max(waiting) if waiting else None})
    return out


# --- manual legs (placed, not on the board) ---


class ManualLegError(ValueError):
    """The manual leg can't be resolved (unknown or ambiguous player, no game that day). Message is for the user."""


def pick_player(found: list[StatzPlayer], name: str, slug: str | None) -> StatzPlayer:
    if slug:
        hit = [p for p in found if p.slug == slug]
        if hit:
            return hit[0]
        raise ManualLegError(f"no Statz player {slug!r} for {name!r}")
    exact = [p for p in found if normalize(p.name) == normalize(name)]
    found = exact or found
    if len(found) == 1:
        return found[0]
    if not found:
        raise ManualLegError(f"Statz has no player named {name!r}")
    raise ManualLegError(f"{name!r} matches {len(found)} players: "
                         + ", ".join(f"{p.name} ({p.team}, {p.slug})" for p in found) + "; pick one")


def find_game(games: list[Game], team: str, day: date) -> Game | None:
    """The team's game on `day` (New York). A final game has no kickoff in Statz, so it's taken on its
    week alone (a team plays once a week); the event lookup then confirms the date."""
    mine = [g for g in games if team in (g.away.abbr, g.home.abbr)]
    exact = [g for g in mine if g.kickoff and g.kickoff.astimezone(ET).date() == day]
    return (exact or [g for g in mine if g.kickoff is None] or [None])[0]


def event_slug(game: Game, day: date) -> str:
    """Polymarket event slug: nfl-{away}-{home}-{New York date}, Polymarket's codes in lower case."""
    pm = {v: k for k, v in TEAM_FIX.items()}
    return f"nfl-{pm.get(game.away.abbr, game.away.abbr).lower()}-{pm.get(game.home.abbr, game.home.abbr).lower()}-{day.isoformat()}"


def find_market(event: dict, player: StatzPlayer, stat: str, line: int) -> dict | None:
    """The event's market for this player, stat and line (N or more), open or resolved."""
    for m in event.get("markets", []):
        if (MARKET_TYPE_TO_STAT.get(m.get("sportsMarketType")) == stat and m.get("line") is not None
                and value_needed(float(m["line"])) == line
                and normalize((m.get("metadata") or {}).get("playerName") or "") == normalize(player.name)):
            return m
    return None


def manual_leg(player: StatzPlayer, game: Game, day: date, grids: dict[str, TeamGrid] | None,
               injuries: list[Injury] | None, event_id: str, market: dict | None, stat: str, line: int,
               now: datetime, *, k: float = config.PRIOR_WEIGHT, m: float = config.PRIOR_MEAN,
               theta: float = config.FEE_TIERS[config.FEE_TIER]) -> dict:
    """A leg the user placed that isn't on the board. Pure.

    p_raw / p_adj and the streak come from the team grids only before kickoff. The price (and so the
    edge) comes from the market's best ask only while it's open before kickoff. A leg whose market was
    found settles from Polymarket like a board leg; one without settles from Statz or by hand."""
    team = player.team
    opponent = game.home.abbr if game.away.abbr == team else game.away.abbr
    ko_raw = (market or {}).get("gameStartTime")
    kickoff = (datetime.fromisoformat(ko_raw).astimezone(timezone.utc) if ko_raw else game.kickoff
               or datetime.combine(day, datetime.min.time(), tzinfo=ET).astimezone(timezone.utc))
    started = kickoff <= now
    inj = next((i for i in injuries or [] if i.slug == player.slug), None)
    desc = (market or {}).get("description") or ""
    ask = _quote(market.get("bestAskQuote")) if market and market.get("status") == "MARKET_STATUS_OPEN" and not started else None
    notes = ["manual"]
    leg = {"game_id": event_id, "game_date": day.isoformat(), "date": day.isoformat(), "kickoff": kickoff.isoformat(),
           "player": player.name, "statz_slug": player.slug, "team": team, "statz_team": team, "opponent": opponent,
           "stat": stat, "line": line, "ask": ask, "fee": None, "cost": None, "p_raw": None, "p_adj": None,
           "edge_raw": None, "edge_adj": None, "comfort": None, "streak": None, "streak_season": None,
           "hits": None, "games": None,
           "injury": inj.status if inj else ("Healthy" if injuries is not None else "unknown"),
           "dnp_rule": ("LFMP" if all(p in desc for p in DNP_LFMP) else "UNKNOWN") if market else "",
           "market_slug": market["slug"] if market else "",
           "market_url": f"https://polymarket.us/sports/nfl/{event_id}" if market else ""}
    if not market:
        notes.append("no Polymarket market found: settles from Statz or by hand")
    if started:
        notes.append("game started: no p")
    elif grids is None:
        notes.append("Statz grids failed: no p")
    else:
        games, window = history(grids, player.slug, stat)
        met = prop_metrics(games, window, line, ask, stat, season_of(day), k=k, m=m, theta=theta,
                           near_miss=config.NEAR_MISS, usage_recent=config.USAGE_RECENT)
        leg |= {c: met[c] for c in ("fee", "cost", "p_raw", "p_adj", "edge_raw", "edge_adj", "comfort", "streak",
                                    "streak_season", "hits", "games")}
    return {**leg, "flag_text": ", ".join(notes)}


def resolve_manual_leg(name: str, stat: str, line: int, day: date, slug: str | None = None,
                       now: datetime | None = None, theta: float = config.FEE_TIERS[config.FEE_TIER]) -> dict:
    """Look the player, his game and its market up (Statz, then one Polymarket event call) and build the
    manual leg. Raises ManualLegError with a message for the user."""
    import httpx

    from nfl_spi.sources.polymarket_us import fetch_event
    from nfl_spi.sources.statz_nfl import GRID_STATS, GridCache, Statz

    if stat not in config.STATS:
        raise ManualLegError(f"stat must be one of {', '.join(config.STATS)}")
    if line < 1:
        raise ManualLegError("line is the number needed (N or more), at least 1")
    now = now or datetime.now(timezone.utc)

    async def go():
        async with Statz() as s:
            found = (await s.search([name]))[name]
            if isinstance(found, str):
                raise ManualLegError(f"Statz search failed: {found}")
            player = pick_player(found, name, slug)
            week_games = await s.games(None)
            game = find_game(week_games, player.team, day)
            week = week_games[0].week if week_games else None
            for w in ([week - 1, week + 1] if week else []):  # a combo logged late, or placed a week ahead
                if game is None and w >= 1:
                    try:
                        game = find_game(await s.games(w), player.team, day)
                    except Exception:
                        pass
            if game is None:
                raise ManualLegError(f"{player.name} ({player.team}) has no game on {day.isoformat()} in Statz")
            got = await s.team_grids({player.team: GRID_STATS[stat]}, GridCache())
            grids = None if any(isinstance(g, str) for g in got.values()) else {st: g for (_, st), g in got.items()}
            inj = (await s.injuries([player.team]))[player.team]
            return player, game, grids, None if isinstance(inj, str) else inj

    try:
        player, game, grids, injuries = asyncio.run(go())
    except ManualLegError:
        raise
    except BaseException as e:
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        while isinstance(e, BaseExceptionGroup) and len(e.exceptions) == 1:
            e = e.exceptions[0]
        if isinstance(e, ManualLegError):
            raise e
        raise ManualLegError(f"Statz failed: {type(e).__name__}: {e}") from e
    eid = event_slug(game, day)
    try:
        market = find_market(fetch_event(eid), player, stat, line)
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 404:
            raise ManualLegError(f"Polymarket failed: {e}") from e
        market = None  # no event for that date: logged without a market
    except httpx.HTTPError as e:
        raise ManualLegError(f"Polymarket failed: {type(e).__name__}: {e}") from e
    return manual_leg(player, game, day, grids, injuries, eid, market, stat, line, now, theta=theta)


# --- the CSV log ---


def combos_path() -> Path:
    return COMBOS_DIR / "combos.csv"


def legs_path() -> Path:
    return COMBOS_DIR / "combo_legs.csv"


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    return picks.load_csv(combos_path(), COMBO_COLS, COMBO_NUM), picks.load_csv(legs_path(), LEG_COLS, LEG_NUM)


def save(combos: pd.DataFrame, legs: pd.DataFrame, now: datetime) -> None:
    """Rescore, then write legs first: a crash between the two writes leaves no combo without its legs."""
    combos = rescore(combos, legs, now)
    picks.save_csv(legs, legs_path(), LEG_COLS)
    picks.save_csv(combos, combos_path(), COMBO_COLS)


def leg_row(leg: Mapping, combo_id: str, leg_no: int, source: str) -> dict:
    """A combo leg frozen as it was at logging time. `leg` is a board row (after add_flags) or a manual leg."""
    ko = leg["kickoff"]
    return {**{c: leg.get(c) for c in LEG_INFO}, "combo_id": combo_id, "leg_no": leg_no, "source": source,
            "game_date": game_date(leg), "kickoff": ko if isinstance(ko, str) else ko.isoformat(),
            "flags": leg.get("flag_text", leg.get("flags", "")) or "",
            "status": PENDING, "actual": None, "pnl": None, "settled_at": None, "settled_by": None, "note": "",
            "settlement_px": None, "lfmp": None,
            "opp_def_stat": leg.get("def_stat") or "", "opp_def_rank": _int(leg.get("def_rank"))}


def _int(x) -> int | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else int(x)


def _validate(cost: float, multiplier: float) -> None:
    if not (cost > 0 and multiplier > 1):
        raise ValueError("cost must be > 0 and the multiplier > 1")


def add_combo(legs: list[tuple[Mapping, str]], cost: float, multiplier: float, placed_at: datetime,
              now: datetime | None = None, note: str = "") -> str:
    """Log a placed combo: `legs` = (leg, source) pairs, source 'board' or 'manual'. Returns its combo_id."""
    _validate(cost, multiplier)
    if len(legs) < 2:
        raise ValueError("a combo has at least 2 legs")
    now = now or datetime.now(timezone.utc)
    combos, all_l = load()
    cid = uuid.uuid4().hex[:10]
    new_legs = pd.DataFrame([leg_row(l, cid, i + 1, src) for i, (l, src) in enumerate(legs)])
    combo = {"combo_id": cid, "placed_at": placed_at.isoformat(), "cost": cost, "multiplier": multiplier,
             "status": PENDING, "payout": None, "pnl": None, "settled_at": None, "note": note}
    save(pd.concat([combos, pd.DataFrame([combo])], ignore_index=True),
         pd.concat([all_l, new_legs], ignore_index=True), now)
    return cid


def _find(combos: pd.DataFrame, combo_id: str) -> int:
    hit = combos.index[combos.combo_id == combo_id]
    if not len(hit):
        raise KeyError(f"no combo {combo_id}")
    return hit[0]


def _leg(legs: pd.DataFrame, combo_id: str, leg_no: int) -> int:
    j = legs.index[(legs.combo_id == combo_id) & (legs.leg_no == leg_no)]
    if not len(j):
        raise KeyError(f"combo {combo_id} has no leg {leg_no}")
    return j[0]


def edit_combo(combo_id: str, *, cost: float | None = None, multiplier: float | None = None,
               note: str | None = None, now: datetime | None = None) -> None:
    combos, legs = load()
    i = _find(combos, combo_id)
    new_cost = float(combos.loc[i, "cost"]) if cost is None else cost
    new_mult = float(combos.loc[i, "multiplier"]) if multiplier is None else multiplier
    _validate(new_cost, new_mult)
    combos.loc[i, ["cost", "multiplier"]] = [new_cost, new_mult]
    if note is not None:
        combos.loc[i, "note"] = note
    save(combos, legs, now or datetime.now(timezone.utc))


def delete_combo(combo_id: str, now: datetime | None = None) -> None:
    combos, legs = load()
    _find(combos, combo_id)
    save(combos[combos.combo_id != combo_id], legs[legs.combo_id != combo_id], now or datetime.now(timezone.utc))


def remove_leg(combo_id: str, leg_no: int, now: datetime | None = None) -> None:
    combos, legs = load()
    _find(combos, combo_id)
    _leg(legs, combo_id, leg_no)
    if (legs.combo_id == combo_id).sum() <= 2:
        raise ValueError("a combo keeps at least 2 legs; delete the combo instead")
    save(combos, legs[~((legs.combo_id == combo_id) & (legs.leg_no == leg_no))], now or datetime.now(timezone.utc))


def add_leg(combo_id: str, leg: Mapping, source: str, now: datetime | None = None) -> None:
    combos, legs = load()
    _find(combos, combo_id)
    mine = legs[legs.combo_id == combo_id]
    n = int(mine.leg_no.max()) + 1 if len(mine) else 1
    save(combos, pd.concat([legs, pd.DataFrame([leg_row(leg, combo_id, n, source)])], ignore_index=True),
         now or datetime.now(timezone.utc))


def set_lfmp(combo_id: str, leg_no: int, lfmp: float | None, now: datetime | None = None) -> None:
    """The user confirms (or clears) a void leg's last fair market price, 0..1."""
    if lfmp is not None and not 0 <= lfmp <= 1:
        raise ValueError("LFMP is a price between 0 and 1")
    combos, legs = load()
    _find(combos, combo_id)
    j = _leg(legs, combo_id, leg_no)
    if legs.loc[j, "status"] != VOID:
        raise ValueError("only a void leg (no snap, or the game was postponed) settles at an LFMP")
    legs.loc[j, "lfmp"] = lfmp
    save(combos, legs, now or datetime.now(timezone.utc))


def settle_leg_by_hand(combo_id: str, leg_no: int, result: str, price: float | None = None,
                       now: datetime | None = None) -> None:
    """Hit / miss / void by hand, for a leg Polymarket and Statz can't settle (a Statz blank, no market).
    A void with a price confirms that price as its LFMP."""
    now = now or datetime.now(timezone.utc)
    combos, legs = load()
    _find(combos, combo_id)
    j = _leg(legs, combo_id, leg_no)
    picks._apply(legs, j, picks.manual(result, legs.loc[j, "cost"], price), now)
    legs.loc[j, "lfmp"] = price if result == VOID else None
    save(combos, legs, now)


# --- settlement (I/O) ---


def settle_pending(now: datetime | None = None) -> tuple[int, dict[str, str]]:
    """Settle due combo legs (Polymarket first, then Statz; picks.settle_legs) and rescore the combos.
    A void leg keeps Polymarket's price in settlement_px as a suggestion; its LFMP waits for the user."""
    now = now or datetime.now(timezone.utc)
    combos, legs = load()
    if legs.empty:
        return 0, {}
    new, settled, errors = picks.settle_legs(legs, now)
    if not new.equals(legs) or not rescore(combos, new, now).equals(combos):
        save(combos, new, now)
    return settled, errors
