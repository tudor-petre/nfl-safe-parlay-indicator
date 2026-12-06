"""Pick log (data/picks.csv, gitignored). SPEC.md "Pick log". Ported from the NBA app's src/spi/picks.py.

A pick freezes one leg exactly as the board showed it when logged: price (the book fill for the stake
when the order book was read, else the event's best ask, and which one), fee, cost, p_raw / p_adj,
edges, streak, flags and injury. One pick per market. Settlement comes in a later step.
"""

import os
import tempfile
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

import pandas as pd

from nfl_spi.filters import ET

# NFL_SPI_PICKS_PATH lets a test session use a scratch log instead of the real one.
PICKS_PATH = Path(os.environ.get("NFL_SPI_PICKS_PATH") or Path(__file__).resolve().parents[2] / "data" / "picks.csv")

LOGGED = ["logged_at", "game_id", "game_date", "kickoff", "player", "statz_slug", "team", "statz_team", "opponent",
          "stat", "line", "ask", "price_source", "fill_price", "fee", "cost", "p_raw", "p_adj", "edge_raw", "edge_adj",
          "comfort", "streak", "streak_season", "hits", "games", "flags", "injury", "dnp_rule", "market_slug", "market_url"]
SETTLED = ["status", "actual", "pnl", "settled_at", "settled_by", "note"]
COLUMNS = LOGGED + SETTLED
NUMERIC = ["line", "ask", "fill_price", "fee", "cost", "p_raw", "p_adj", "edge_raw", "edge_adj", "comfort", "streak",
           "streak_season", "hits", "games", "actual", "pnl"]
PENDING = "pending"


def new_pick(row: Mapping, now: datetime) -> dict:
    """A pick from one board row (after flags and fills), frozen at the moment it was logged."""
    pick = {c: row.get(c) for c in LOGGED if c in row}
    kickoff = row["kickoff"]
    return {**pick, "logged_at": now.isoformat(), "game_date": kickoff.astimezone(ET).date().isoformat(),
            "kickoff": kickoff.isoformat(), "flags": row.get("flag_text", ""),
            "status": PENDING, "actual": None, "pnl": None, "settled_at": None, "settled_by": None, "note": ""}


def load_picks(path: Path = PICKS_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c].mask(df[c] == ""), errors="coerce")
    return df.reindex(columns=COLUMNS)


def save_picks(df: pd.DataFrame, path: Path = PICKS_PATH) -> None:
    """Atomic: write a temp file next to it, then rename, so a crash never leaves a half-written log."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", newline="") as f:
            df.reindex(columns=COLUMNS).to_csv(f, index=False)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def append_pick(pick: dict, path: Path = PICKS_PATH) -> bool:
    """False (and nothing written) if this market is already in the log."""
    df = load_picks(path)
    if pick["market_slug"] in set(df.market_slug):
        return False
    save_picks(pd.concat([df, pd.DataFrame([pick])], ignore_index=True), path)
    return True
