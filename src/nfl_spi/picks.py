"""Leg settlement, and the old single-pick log (data/picks.csv, gitignored; history only, nothing new is
logged to it). SPEC.md "Pick log". Combo legs (nfl_spi.combos) settle with the same rules.

Settlement of a leg (per contract, cost = price + fee at log time; a leg without a price has no P&L):
1. Polymarket's own result, from one event call per game: YES settles 1 -> hit (P&L 1 - cost), 0 -> miss
   (-cost), anything else -> void at that price (he didn't take a snap, or the game moved: P&L price - cost).
2. Until Polymarket has resolved, Statz's team grid once it has the game: a figure -> hit / miss on it.
   A blank stays pending ("did he play?"): one special-teams snap counts as playing on Polymarket, so a
   blank can be a real miss, never guessed as a void. Statz-settled picks are re-checked against
   Polymarket later, and Polymarket's result replaces Statz's.
3. Anything else: settle it by hand (hit / miss / void).
"""

import asyncio
import json
import os
import tempfile
from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from nfl_spi.models import TeamGrid
from nfl_spi.sources.polymarket_us import fetch_event
from nfl_spi.sources.statz_nfl import GRID_STATS, GridCache, Statz

# NFL_SPI_PICKS_PATH lets a test session use a scratch log instead of the real one.
PICKS_PATH = Path(os.environ.get("NFL_SPI_PICKS_PATH") or Path(__file__).resolve().parents[2] / "data" / "picks.csv")

LOGGED = ["logged_at", "game_id", "game_date", "kickoff", "player", "statz_slug", "team", "statz_team", "opponent",
          "stat", "line", "ask", "price_source", "fill_price", "fee", "cost", "p_raw", "p_adj", "edge_raw", "edge_adj",
          "comfort", "streak", "streak_season", "hits", "games", "flags", "injury", "dnp_rule", "market_slug", "market_url"]
SETTLED = ["status", "actual", "pnl", "settled_at", "settled_by", "note"]
COLUMNS = LOGGED + SETTLED
NUMERIC = ["line", "ask", "fill_price", "fee", "cost", "p_raw", "p_adj", "edge_raw", "edge_adj", "comfort", "streak",
           "streak_season", "hits", "games", "actual", "pnl"]
PENDING, HIT, MISS, VOID = "pending", "hit", "miss", "void"


def load_csv(path: Path, columns: list[str], numeric: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=columns)
    df = pd.read_csv(path, dtype=str, keep_default_na=False).reindex(columns=columns, fill_value="")
    for c in numeric:
        df[c] = pd.to_numeric(df[c].mask(df[c] == ""), errors="coerce")
    return df


def save_csv(df: pd.DataFrame, path: Path, columns: list[str]) -> None:
    """Atomic: write a temp file next to it, then rename, so a crash never leaves a half-written log."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", newline="") as f:
            df.reindex(columns=columns).to_csv(f, index=False)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def load_picks(path: Path = PICKS_PATH) -> pd.DataFrame:
    return load_csv(path, COLUMNS, NUMERIC)


def save_picks(df: pd.DataFrame, path: Path = PICKS_PATH) -> None:
    save_csv(df, path, COLUMNS)


# --- settlement (pure) ---


def _pnl(value: float, cost) -> float | None:
    """P&L per contract of a leg that paid `value`; None for a leg logged without a price (manual)."""
    return None if cost is None or pd.isna(cost) else value - cost


def from_polymarket(market: Mapping | None, cost: float | None) -> dict | None:
    """Settlement from a market in a Polymarket event payload, or None while it isn't resolved.
    settlement_px = what the market paid: 1, 0, or a void's last fair market price."""
    if not market or market.get("status") != "MARKET_STATUS_RESOLVED":
        return None
    yes = float(json.loads(market["outcomePrices"])[0])  # a JSON-encoded string: '["1","0"]'
    if yes == 1:
        return {"status": HIT, "pnl": _pnl(1, cost), "settled_by": "polymarket", "note": "", "settlement_px": yes}
    if yes == 0:
        return {"status": MISS, "pnl": _pnl(0, cost), "settled_by": "polymarket", "note": "", "settlement_px": yes}
    return {"status": VOID, "pnl": _pnl(yes, cost), "settled_by": "polymarket", "settlement_px": yes,
            "note": f"settled at {yes:g} (last fair market price: no snap, or the game was moved)"}


def from_statz(pick: Mapping, grids: Mapping[str, TeamGrid]) -> dict | None:
    """Settlement from the player's team grids (by Statz stat), or None to leave the pick pending
    with a note. A figure settles hit / miss; a blank never settles (see the module docstring)."""
    game_date = pick["game_date"]
    values = []
    for stat in GRID_STATS[pick["stat"]]:
        g = grids.get(stat)
        col = next((i for i, gm in enumerate(g.games) if gm.date.isoformat() == game_date), None) if g else None
        if col is None:
            return None  # Statz doesn't have the game yet
        row = g.rows.get(pick["statz_slug"])
        values.append(row.values[col] if row else None)
    if all(v is None for v in values):
        return {"status": PENDING, "note": "no Statz figure for him in this game: did he play? settle by hand"}
    actual = sum(v or 0 for v in values)
    hit = actual >= pick["line"]
    return {"status": HIT if hit else MISS, "actual": actual, "pnl": _pnl(1 if hit else 0, pick.get("cost")),
            "settled_by": "statz", "note": "from Statz; Polymarket's result will replace it once resolved"}


def manual(result: str, cost: float | None, price: float | None = None) -> dict:
    """Settle by hand: hit, miss, or void (at `price` if given, else a refund: P&L 0)."""
    if result == HIT:
        return {"status": HIT, "pnl": _pnl(1, cost), "settled_by": "manual", "note": "settled by hand"}
    if result == MISS:
        return {"status": MISS, "pnl": _pnl(0, cost), "settled_by": "manual", "note": "settled by hand"}
    if result == VOID:
        return {"status": VOID, "pnl": _pnl(price, cost) if price is not None else (None if _pnl(0, cost) is None else 0.0),
                "settled_by": "manual", "settlement_px": price,
                "note": "settled by hand" + (f" at {price:g}" if price is not None else ", refunded")}
    raise ValueError(f"result must be {HIT}, {MISS} or {VOID}")


def summary(df: pd.DataFrame) -> dict:
    """Record and P&L per contract. Voids are counted but left out of hit rate, staked and P&L per $1."""
    done = df[df.status.isin([HIT, MISS])]
    staked = float(done.cost.sum())
    pnl = float(done.pnl.sum())
    return {"hits": int((df.status == HIT).sum()), "misses": int((df.status == MISS).sum()),
            "voids": int((df.status == VOID).sum()), "pending": int((df.status == PENDING).sum()),
            "hit_rate": float((done.status == HIT).mean()) if len(done) else None,
            "staked": staked, "pnl": pnl, "pnl_per_dollar": pnl / staked if staked else None,
            "void_pnl": float(df[df.status == VOID].pnl.sum())}


BUCKETS = [0, 80, 85, 90, 95, 100.0001]  # percent; [80, 85) ... [95, 100]
LABELS = ["<80", "80–85", "85–90", "90–95", "95–100"]


def calibration(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """Predicted (mean `col`) vs actual hit rate per bucket, settled hit / miss picks only."""
    done = df[df.status.isin([HIT, MISS]) & df[col].notna()]
    b = pd.cut(done[col] * 100, BUCKETS, right=False, labels=LABELS)
    g = done.assign(bucket=b, won=done.status.eq(HIT)).groupby("bucket", observed=False)
    return pd.DataFrame({"picks": g.size(), "predicted": g[col].mean(), "actual": g.won.mean()}).reset_index()


# --- settlement (I/O) ---


def _apply(df: pd.DataFrame, i, out: dict, now: datetime) -> bool:
    """Write `out` into row i; True if the row went from unsettled to settled or changed result."""
    before = (df.at[i, "status"], df.at[i, "settled_by"])
    for k, v in out.items():
        if k in df.columns:  # e.g. settlement_px is kept for combo legs only
            df.at[i, k] = v
    if out["status"] != PENDING:
        df.at[i, "settled_at"] = now.isoformat()
    return (out["status"], out.get("settled_by")) != before and out["status"] != PENDING


def _err(e: BaseException) -> str:
    while isinstance(e, BaseExceptionGroup) and len(e.exceptions) == 1:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"


async def _statz_grids(picks: pd.DataFrame) -> dict[str, dict[str, TeamGrid] | str]:
    needs: dict[str, set[str]] = defaultdict(set)
    for _, p in picks.iterrows():
        needs[p.statz_team].update(GRID_STATS[p.stat])
    async with Statz() as s:
        got = await s.team_grids(needs, GridCache())
    out: dict[str, dict[str, TeamGrid] | str] = {}
    for (team, stat), g in got.items():
        if isinstance(g, str):
            out[team] = g
        elif not isinstance(out.get(team), str):
            out.setdefault(team, {})[stat] = g
    return out


def settle_legs(df: pd.DataFrame, now: datetime) -> tuple[pd.DataFrame, int, dict[str, str]]:
    """Settle every pending leg (old single pick or combo leg) whose game has kicked off, and re-check
    Statz-settled ones against Polymarket. A leg without a market (manual leg) skips Polymarket.
    Returns (the updated frame, legs settled or corrected, errors). Failures leave legs as they were."""
    df = df.copy()
    started = pd.to_datetime(df.kickoff, utc=True) < now
    due = df[started & ((df.status == PENDING) | (df.settled_by == "statz"))]
    if due.empty:
        return df, 0, {}
    errors: dict[str, str] = {}
    changed = 0
    events: dict[str, dict] = {}
    for gid in sorted(set(due[due.market_slug != ""].game_id)):
        try:
            events[gid] = {m["slug"]: m for m in fetch_event(gid).get("markets", [])}
        except Exception as e:
            errors[f"Polymarket {gid}"] = _err(e)
    for i, p in due.iterrows():
        out = from_polymarket(events.get(p.game_id, {}).get(p.market_slug), p.cost) if p.market_slug else None
        if out:
            changed += _apply(df, i, {**out, "actual": df.at[i, "actual"] if p.settled_by == "statz" else None}, now)
    waiting = df.loc[due.index][df.loc[due.index].status == PENDING]
    if len(waiting):
        try:
            grids = asyncio.run(_statz_grids(waiting))
        except BaseException as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            grids, errors["Statz"] = {}, _err(e)
        for i, p in waiting.iterrows():
            team = grids.get(p.statz_team)
            if isinstance(team, str):
                errors[f"Statz grid {p.statz_team}"] = team
                continue
            out = from_statz(p, team or {})
            if out:
                changed += _apply(df, i, out, now)
    return df, changed, errors


def settle_pending(path: Path = PICKS_PATH, now: datetime | None = None) -> tuple[int, dict[str, str]]:
    """Settle the old single-pick log (history; nothing new is added to it)."""
    orig = load_picks(path)
    df, changed, errors = settle_legs(orig, now or datetime.now(timezone.utc))
    if not df.equals(orig):
        save_picks(df, path)
    return changed, errors


def settle_by_hand(market_slug: str, result: str, price: float | None = None,
                   path: Path = PICKS_PATH, now: datetime | None = None) -> dict:
    """Settle one pick by hand. Raises KeyError if the market isn't in the log."""
    df = load_picks(path)
    hits = df.index[df.market_slug == market_slug]
    if not len(hits):
        raise KeyError(market_slug)
    i = hits[0]
    _apply(df, i, manual(result, float(df.at[i, "cost"]), price), now or datetime.now(timezone.utc))
    save_picks(df, path)
    return df.loc[i].to_dict()
