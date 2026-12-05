"""Per-prop metrics from SPEC.md "Per-prop metrics". Pure functions: plain data in, plain data out.

p_adjusted, taker_fee, comfort_score and fill_for_stake are the NBA app's (src/spi/analytics.py),
unchanged. NFL-specific: history comes from the team grids (no game logs), streaks cross the season
boundary, and usage replaces minutes.
"""

from datetime import date
from statistics import mean, pstdev
from typing import NamedTuple

from nfl_spi.models import TeamGrid
from nfl_spi.sources.statz_nfl import GRID_STATS

# Where each stat's usage comes from: the grid's sub-value ("42 att", "7 car", "8 tgt") or, for count
# grids with no sub-value, the grid's own values. ANY TD has no usage measure.
USAGE_FROM = {
    "PASS YDS": ("sub", ("passing_yards",)), "PASS TD": ("sub", ("passing_touchdowns",)),
    "COMP": ("sub", ("completions",)), "INT": ("sub", ("interceptions_thrown",)),
    "ATT": ("value", ("passing_attempts",)), "RUSH YDS": ("sub", ("rushing_yards",)),
    "CAR": ("value", ("carries",)), "REC YDS": ("sub", ("receiving_yards",)), "REC": ("sub", ("receptions",)),
    "SCRIM YDS": ("sub", ("rushing_yards", "receiving_yards")),  # carries + targets
}


class Played(NamedTuple):
    """One game the player played, from the team grids."""

    key: str
    date: date
    season: int
    value: float  # the prop's stat
    usage: float | None  # attempts / carries / targets, None when not measured


def season_of(d: date) -> int:
    """NFL season year: games from March to February belong to the season that started in the autumn."""
    return d.year if d.month >= 3 else d.year - 1


def history(grids: dict[str, TeamGrid], slug: str, stat: str) -> tuple[list[Played], int]:
    """(games played newest first, team games in the window) for one player and one of our stats.

    `grids` = the team's grids by Statz stat. A game counts as played if the player has a value in
    any of them (0 is played; a blank is not). In a grid where he has no row, or a blank, on a game
    he played elsewhere, his figure is 0. SCRIM YDS sums rushing and receiving yards per game.
    """
    if not grids:
        return [], 0
    games = max(grids.values(), key=lambda g: len(g.games)).games  # all of a team's grids share its last games
    played_keys = {g.games[i].key for g in grids.values() if slug in g.rows
                   for i, v in enumerate(g.rows[slug].values) if v is not None}

    def cell(statz_stat: str, key: str, field: str) -> float | None:
        g = grids.get(statz_stat)
        row = g.rows.get(slug) if g else None
        if row is None:
            return None
        i = next((i for i, gg in enumerate(g.games) if gg.key == key), None)
        return None if i is None else getattr(row, field)[i]

    kind, usage_stats = USAGE_FROM.get(stat, (None, ()))
    out = []
    for gm in games:
        if gm.key not in played_keys:
            continue
        value = sum(cell(s, gm.key, "values") or 0 for s in GRID_STATS[stat])
        usage_parts = [cell(s, gm.key, "usage" if kind == "sub" else "values") for s in usage_stats]
        usage = sum(u for u in usage_parts if u is not None) if any(u is not None for u in usage_parts) else None
        out.append(Played(gm.key, gm.date, season_of(gm.date), value, usage))
    return out, len(games)


def streak(xs: list[float], t: float, seasons: list[int], season: int) -> tuple[int, int]:
    """(consecutive most-recent games with x >= t, how many of those are in `season`)."""
    s = s_season = 0
    for x, se in zip(xs, seasons):
        if x < t:
            break
        s += 1
        s_season += se == season
    return s, s_season


def streak_label(s: int, s_season: int, n: int, window_full: bool) -> str:
    """'9 (6 this yr)'; '15+ (8 this yr)' when every game in a full window hit: the streak may be longer."""
    head = f"{s}+" if window_full and s == n and s > 0 else str(s)
    return f"{head} ({s_season} this yr)"


def p_adjusted(h: int, n: int, k: float, m: float) -> float | None:
    """Beta-binomial posterior mean (h + k*m') / (n + k), prior mean m' = min(m, h/n).

    Capping the prior at the player's own hit rate means it can only shrink p_adj, never inflate it.
    None when there are no games.
    """
    if n == 0:
        return None
    m = min(m, h / n)
    return (h + k * m) / (n + k)


def taker_fee(ask: float, theta: float) -> float:
    """Polymarket US taker fee per contract, theta * p * (1 - p), unrounded (rounding is per order)."""
    return theta * ask * (1 - ask)


def comfort_score(avg_margin: float, std: float) -> float:
    """0-100: how far the streak's games cleared the line on average, in window standard deviations.

    100 * min(avg_margin / std, 2) / 2: averaging exactly the line -> 0, clearing it by 2 std or
    more on average -> 100. With std == 0 (every game identical) it's 100 if avg_margin > 0, else 0.
    A display aid only; it does not feed edge.
    """
    if std == 0:
        return 100.0 if avg_margin > 0 else 0.0
    return 100 * min(max(avg_margin / std, 0), 2) / 2


def usage_ratio(usage: list[float | None], recent: int) -> float | None:
    """Last-`recent` average over the window average (games with a usage figure only)."""
    u = [x for x in usage if x is not None]
    if len(u) < recent or mean(u) == 0:
        return None
    return mean(u[:recent]) / mean(u)


def prop_metrics(games: list[Played], window: int, t: int, ask: float, stat: str, season: int, *,
                 k: float, m: float, theta: float, near_miss: dict[str, int], usage_recent: int) -> dict:
    """All metrics for one prop, priced at `ask` (the event's best ask; the fill comes from /book later).

    games = his games played, newest first (history()); window = team games in the grid; t = value
    needed; season = the season of the game being bet on.
    """
    xs = [g.value for g in games]
    n = len(xs)
    s, s_season = streak(xs, t, [g.season for g in games], season)
    h = sum(x >= t for x in xs)
    fee = taker_fee(ask, theta)
    cost = ask + fee
    p_raw = 1.0 if s > 0 else None  # hit rate over the active streak; undefined without one
    p_adj = p_adjusted(h, n, k, m)
    in_streak = xs[:s]
    return {
        "streak": s,
        "streak_season": s_season,
        "streak_label": streak_label(s, s_season, n, window_full=window >= 15),
        "hits": h,
        "games": n,
        "games_missed": window - n,
        "hit_rate": h / n if n else None,
        "fee": fee,
        "cost": cost,
        "p_raw": p_raw,
        "p_adj": p_adj,
        "edge_raw": p_raw - cost if p_raw is not None else None,
        "edge_adj": p_adj - cost if p_adj is not None else None,
        "min_margin": min(in_streak) - t if s else None,
        "avg_margin": mean(x - t for x in in_streak) if s else None,
        "std": pstdev(xs) if n else None,
        "near_misses": sum(x - t <= near_miss[stat] for x in in_streak),
        "comfort": comfort_score(mean(x - t for x in in_streak), pstdev(xs)) if s else None,
        "usage_ratio": usage_ratio([g.usage for g in games], usage_recent),
    }


def fill_for_stake(asks: list[tuple[float, float]], stake: float, theta: float) -> dict:
    """Buy `stake` dollars of YES by walking the ask levels (price, contracts), cheapest first.

    Returns avg_price (dollars per contract, before fees), contracts, spent (dollars, at most stake),
    fee_per_contract (taker fee theta*p*(1-p) charged per fill at each level's price, on top of the
    stake) and filled (False when the whole book is worth less than the stake: "thin").
    Contract amounts are not rounded to the exchange's 0.01 step.
    """
    spent = contracts = fee = 0.0
    for px, qty in sorted(asks):
        left = stake - spent
        if left <= 1e-9:
            break
        if px <= 0 or qty <= 0:
            continue
        take = min(qty, left / px)
        spent += take * px
        contracts += take
        fee += taker_fee(px, theta) * take
    if contracts == 0:
        return {"avg_price": None, "contracts": 0.0, "spent": 0.0, "fee_per_contract": None, "filled": False}
    return {"avg_price": spent / contracts, "contracts": contracts, "spent": spent,
            "fee_per_contract": fee / contracts, "filled": spent >= stake - 1e-6}
