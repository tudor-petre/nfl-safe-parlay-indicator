"""Optional filters (SPEC.md "Filters"). Pure functions: plain data in, plain data out.

Ported from the NBA app (src/spi/filters.py); minutes stability -> usage stability and back-to-back
-> short week. Each check returns True (flag applies), False (it doesn't) or None (no data to tell:
no projection, no usage figures, the schedule call failed). Flags are always computed and shown; a
filter toggle only decides whether flagged rows are hidden. A row is never hidden on a None.
"""

from collections.abc import Iterable
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd

from nfl_spi import config
from nfl_spi.models import Game

ET = ZoneInfo("America/New_York")


def usage_unstable(ratio: float | None, *, min_ratio: float) -> bool | None:
    """Last-3 average usage below min_ratio x the window average (analytics.usage_ratio)."""
    return None if ratio is None or pd.isna(ratio) else ratio < min_ratio


def short_week(previous_game: date | None, kickoff: datetime, *, days: int) -> bool | None:
    """Kickoff (New York date) within `days` days of the team's previous game."""
    if previous_game is None or pd.isna(previous_game):
        return None
    return (kickoff.astimezone(ET).date() - previous_game).days <= days


def blowout_risk(team: str, games: list[Game] | None, *, threshold: float) -> bool | None:
    """Either side of the player's game has a Statz win probability >= threshold (percent)."""
    if games is None:
        return None
    for g in games:
        if team in (g.away.abbr, g.home.abbr):
            probs = [p for p in (g.away.win_probability, g.home.win_probability) if p is not None]
            return max(probs) >= threshold if probs else None
    return None


def projection_short(projection: float | None, line: int, *, margin: float) -> bool | None:
    """Statz projection below the line + margin."""
    return None if projection is None or pd.isna(projection) else projection < line + margin


def injury_flagged(status: str, reserve: bool, hide: Iterable[str]) -> bool:
    """Status is one of `hide`, or he is on a reserve list and "Reserve" is in `hide`."""
    hide = set(hide)
    return status in hide or (bool(reserve) and "Reserve" in hide)


def weather_flag(stat: str, w: dict | None, *, wind: float = config.WEATHER_WIND_MPH,
                 precip: float = config.WEATHER_PRECIP_IN) -> bool | None:
    """Kickoff-hour wind >= `wind` mph, precipitation >= `precip` in/hr or any snow, at an open-air
    stadium, for passing / catching legs. Domes and other stats: False. Retractable roof or no forecast: None."""
    if stat not in config.WEATHER_STATS:
        return False
    if not w:
        return None
    if w.get("roof") == "dome":
        return False
    if w.get("roof") != "open" or w.get("error") or w.get("wind") is None:
        return None
    return w["wind"] >= wind or w["precip"] >= precip or w["snow"] > 0


def defense_flag(stat: str, d: dict | None, *, top_n: int = config.TOUGH_D_TOP_N,
                 min_games: int = config.DEF_MIN_GAMES) -> bool | None:
    """Opponent ranks top `top_n` on the defensive stat mapped to `stat` (config.DEF_STATS). Unmapped
    stats: False. No ranks, or fewer than `min_games` games this season (too early): None. Informational."""
    key = config.DEF_STATS.get(stat)
    if key is None:
        return False
    if not d or key not in d or d.get("games", 0) < min_games:
        return None
    return d[key][0] <= top_n


def best_leg_per_game(df: pd.DataFrame, rank_by: str) -> pd.Series:
    """True for the single highest-`rank_by` row of each game (ties: first row). Display only."""
    if not len(df):
        return pd.Series(dtype=bool)
    best = df.dropna(subset=[rank_by]).groupby("game_id")[rank_by].idxmax()
    return pd.Series(df.index.isin(best.to_numpy()), index=df.index)


def flag_state(v) -> bool | None:
    """Normalize a flag cell (Python bool, numpy bool or None/NaN) to True / False / None."""
    return None if v is None or (isinstance(v, float) and pd.isna(v)) else bool(v)


FLAG_LABELS = {"usage": "usage", "short_week": "short week", "blowout": "blowout",
               "projection": "proj<line", "injury": "injury", "weather": "weather",
               "defense": "tough D"}


def add_flags(df: pd.DataFrame, *, games: list[Game] | None, usage_min_ratio: float, short_week_days: int,
              blowout_threshold: float, projection_margin: dict[str, float], injury_hide: Iterable[str],
              weather: dict[str, dict] | None = None, defense: dict[str, dict] | None = None) -> pd.DataFrame:
    """Adds flag_<name> columns (True / False / None) and a readable `flag_text` column ("?" = unknown),
    plus weather_<roof/wind/precip/snow/temp/error> from `weather` (event slug -> game_weather entry)
    and def_<stat/rank/value/avg/tied/games/name> from `defense` (opponent -> Statz.def_ranks entry).

    Needs columns: team, opponent, kickoff, stat, line, usage_ratio, previous_game, projection, injury,
    injury_reserve, team_mismatch, statz_team.
    """
    if not len(df):
        return df
    hide = list(injury_hide)
    opp = defense or {}
    out = df.assign(
        flag_usage=[usage_unstable(r, min_ratio=usage_min_ratio) for r in df.usage_ratio],
        flag_short_week=[short_week(p, k, days=short_week_days) for p, k in zip(df.previous_game, df.kickoff)],
        flag_blowout=[blowout_risk(t, games, threshold=blowout_threshold) for t in df.team],
        flag_projection=[projection_short(p, ln, margin=projection_margin[s])
                         for p, ln, s in zip(df.projection, df.line, df.stat)],
        flag_injury=[injury_flagged(s, r, hide) for s, r in zip(df.injury, df.injury_reserve)],
        flag_weather=[weather_flag(s, (weather or {}).get(g)) for s, g in zip(df.stat, df.game_id)],
        **{f"weather_{k}": [(weather or {}).get(g, {}).get(k) for g in df.game_id]
           for k in ("roof", "wind", "precip", "snow", "temp", "error")},
        flag_defense=[defense_flag(s, opp.get(o)) for s, o in zip(df.stat, df.opponent)],
        def_stat=[config.DEF_STATS.get(s) for s in df.stat],
        **{f"def_{k}": [opp.get(o, {}).get(config.DEF_STATS.get(s), (None,) * 4)[i] for s, o in zip(df.stat, df.opponent)]
           for i, k in enumerate(("rank", "value", "avg", "tied"))},
        def_games=[opp.get(o, {}).get("games") for o in df.opponent],
        def_name=[opp.get(o, {}).get("name") for o in df.opponent],
    )

    def text(r) -> str:
        parts = [label if flag_state(r[f"flag_{k}"]) else f"{label}?" for k, label in FLAG_LABELS.items()
                 if flag_state(r[f"flag_{k}"]) is not False
                 and not (k == "defense" and flag_state(r[f"flag_{k}"]) is None)]  # unknown D rank: not a warning
        if r.get("team_mismatch"):
            parts.append(f"team? Statz has {r.statz_team}")
        return ", ".join(parts)

    return out.assign(flag_text=[text(r) for _, r in out.iterrows()])


def apply_filters(df: pd.DataFrame, hide: Iterable[str]) -> pd.DataFrame:
    """Drop rows whose flag is True for every name in `hide` (e.g. {"usage", "short_week"}). None never hides."""
    if not len(df):
        return df
    keep = pd.Series(True, index=df.index)
    for name in hide:
        keep &= df[f"flag_{name}"].map(lambda v: flag_state(v) is not True)
    return df[keep]
