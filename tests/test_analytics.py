import json
from datetime import date
from math import sqrt
from pathlib import Path

import pytest

from nfl_spi import analytics as a
from nfl_spi import config
from nfl_spi.sources.statz_nfl import parse_team_grid

THETA = 0.11
FX = Path(__file__).parent / "fixtures" / "statz"
GRIDS = {s: parse_team_grid(json.loads((FX / f"grid_hou_{s}.json").read_text())["structuredContent"], "HOU", s)
         for s in ("passing_yards", "rushing_yards", "receiving_yards", "receptions", "carries")}
WR = next(slug for slug, r in GRIDS["receiving_yards"].rows.items() if r.name == "Ezra Hale")
QB = "rowan-pike-102"


def games(xs, seasons=None):
    """Played entries newest first; all this season (2026) unless `seasons` says otherwise."""
    seasons = seasons or [2026] * len(xs)
    return [a.Played(str(i), date(2026, 11, 1), se, x, None) for i, (x, se) in enumerate(zip(xs, seasons))]


def metrics(xs, t, ask=0.80, stat="REC YDS", seasons=None, window=15):
    return a.prop_metrics(games(xs, seasons), window, t, ask, stat, 2026, k=config.PRIOR_WEIGHT,
                          m=config.PRIOR_MEAN, theta=THETA, near_miss=config.NEAR_MISS, usage_recent=3)


# --- p_adj: the spec's examples ---


@pytest.mark.parametrize("h, n, p", [(8, 8, 16 / 18), (12, 12, 20 / 22), (13, 15, 21 / 25)])
def test_p_adj_spec_examples(h, n, p):
    assert a.p_adjusted(h, n, 10, 0.80) == pytest.approx(p)  # 0.889, 0.909, 0.84


def test_p_adj_low_hit_rate_is_not_pulled_up_and_no_games_is_none():
    assert a.p_adjusted(3, 8, 10, 0.80) == pytest.approx(3 / 8)
    assert a.p_adjusted(0, 0, 10, 0.80) is None


# --- streaks across the season boundary ---


def test_streak_counts_this_season_part():
    assert a.streak([30, 20, 50, 5], 20, [2026, 2026, 2025, 2025], 2026) == (3, 2)
    assert a.streak([19, 30], 20, [2026, 2026], 2026) == (0, 0)


def test_streak_label():
    assert a.streak_label(9, 6, 11, window_full=True) == "9 (6 this yr)"
    assert a.streak_label(15, 11, 15, window_full=True) == "15+ (11 this yr)"  # every game in a full window hit
    assert a.streak_label(10, 10, 10, window_full=False) == "10 (10 this yr)"  # short window: the streak is exact


@pytest.mark.parametrize("d, season", [(date(2026, 9, 13), 2026), (date(2026, 1, 18), 2025), (date(2027, 2, 7), 2026)])
def test_season_of(d, season):
    assert a.season_of(d) == season


def test_metrics_streak_crossing_seasons():
    r = metrics([40, 35, 30, 25, 20, 10], 20, seasons=[2026, 2026, 2025, 2025, 2025, 2025])
    assert (r["streak"], r["streak_season"], r["streak_label"]) == (5, 2, "5 (2 this yr)")
    assert (r["hits"], r["games"], r["games_missed"]) == (5, 6, 9)


# --- history from the team grids ---


def test_history_games_played_only_and_window():
    h, window = a.history(GRIDS, WR, "REC YDS")
    assert window == 15 and len(h) == 11  # 4 team games missed
    assert [p.value for p in h][:3] == [133, 66, 113] and h[0].usage == 4  # targets
    assert [p.season for p in h].count(2025) == 2


def test_history_zero_when_no_row_but_played_elsewhere():
    h, _ = a.history(GRIDS, QB, "REC YDS")  # the QB has no receiving row
    assert len(h) == 15 and all(p.value == 0 for p in h) and all(p.usage is None for p in h)


def test_history_scrimmage_sums_rushing_and_receiving():
    rush = {p.key: p.value for p in a.history(GRIDS, WR, "RUSH YDS")[0]}
    rec = {p.key: p.value for p in a.history(GRIDS, WR, "REC YDS")[0]}
    scrim = a.history(GRIDS, WR, "SCRIM YDS")[0]
    assert [p.value for p in scrim] == [rush[p.key] + rec[p.key] for p in scrim]
    assert scrim[5].value == 77  # 7 rushing + 70 receiving


def test_history_usage_from_count_grid_values():
    h, _ = a.history(GRIDS, QB, "CAR")
    assert [p.usage for p in h][:4] == [p.value for p in h][:4] == [3, 6, 3, 3]


def test_history_player_with_no_rows_has_no_games():
    assert a.history(GRIDS, "found-by-search-only", "REC") == ([], 15)
    r = a.prop_metrics([], 15, 3, 0.8, "REC", 2026, k=10, m=0.8, theta=THETA, near_miss=config.NEAR_MISS, usage_recent=3)
    assert (r["games"], r["streak"], r["p_adj"], r["edge_adj"], r["hit_rate"]) == (0, 0, None, None, None)


# --- fee, cost, edge, comfort, usage ---


def test_fee_cost_and_edges():
    r = metrics([25] * 8, 20, ask=0.80)  # 8/8 -> p_adj 0.889
    assert r["fee"] == pytest.approx(0.11 * 0.8 * 0.2)  # 0.0176
    assert r["cost"] == pytest.approx(0.8176)
    assert r["edge_raw"] == pytest.approx(1 - 0.8176)
    assert r["edge_adj"] == pytest.approx(16 / 18 - 0.8176)


def test_comfort_metrics_and_near_misses_per_stat():
    r = metrics([24, 22, 20, 26], 20)  # REC YDS tolerance 5
    assert (r["min_margin"], r["avg_margin"]) == (0, 3)
    assert r["std"] == pytest.approx(sqrt(5))
    assert r["near_misses"] == 3  # +4, +2, +0 are within 5 yards
    assert r["comfort"] == pytest.approx(100 * (3 / sqrt(5)) / 2)
    assert metrics([3, 2, 2], 2, stat="ANY TD")["near_misses"] == 2  # TD tolerance 0: only exact hits


@pytest.mark.parametrize("avg_margin, std, score", [(0, 3.0, 0), (2, 2.0, 50), (1, 4.0, 12.5), (5, 1.0, 100), (3, 0.0, 100), (0, 0.0, 0)])
def test_comfort_score(avg_margin, std, score):
    assert a.comfort_score(avg_margin, std) == pytest.approx(score)


def test_no_active_streak():
    r = metrics([15, 25, 25], 20)
    assert r["streak"] == 0 and r["p_raw"] is None and r["edge_raw"] is None and r["comfort"] is None


def test_usage_ratio():
    assert a.usage_ratio([4, 4, 4, 8, 8, 8], 3) == pytest.approx(4 / 6)
    assert a.usage_ratio([None, 6, 6, 6], 3) == pytest.approx(1.0)  # games without a figure are skipped
    assert a.usage_ratio([5, 5], 3) is None and a.usage_ratio([0, 0, 0], 3) is None


# --- stake fill (the NBA app's tests) ---


def test_fill_dust_level_then_real_depth():
    f = a.fill_for_stake([(0.82, 0.01), (0.84, 21), (0.85, 242)], 20, THETA)
    assert f["filled"] and f["spent"] == pytest.approx(20)
    assert f["avg_price"] == pytest.approx(20 / (0.01 + 21 + 2.3518 / 0.85))  # 0.84116, not the 0.82 dust


def test_fill_multi_level_unsorted_input():
    f = a.fill_for_stake([(0.60, 100), (0.50, 10)], 10, THETA)
    assert f["filled"] and f["avg_price"] == pytest.approx(6 / 11)


def test_fill_unfillable_book_is_thin():
    f = a.fill_for_stake([(0.90, 5), (0.95, 5)], 20, THETA)
    assert not f["filled"] and f["spent"] == pytest.approx(9.25) and f["avg_price"] == pytest.approx(0.925)


def test_fill_empty_book():
    assert a.fill_for_stake([], 20, THETA)["avg_price"] is None
