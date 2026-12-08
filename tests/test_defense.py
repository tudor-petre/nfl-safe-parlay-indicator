"""Tough-defense flag: rank with ties, the stat mapping, the early-season rule and the Statz parser (synthetic fixture)."""

import json
import logging
from pathlib import Path

import pytest

from nfl_spi import config
from nfl_spi.filters import defense_flag
from nfl_spi.sources.statz_nfl import parse_def_ranks, rank_with_ties
from nfl_spi.stadiums import STADIUMS

SC = json.loads((Path(__file__).parent / "fixtures/statz/def_ranks.json").read_text())["structuredContent"]
YPA = "opp_yards_per_pass_attempt"


def test_rank_with_ties():
    assert rank_with_ties([5.7, 6.1, 6.5, 6.5, 6.6]) == [1, 2, 3, 3, 5]
    assert rank_with_ties([7.0, 6.0, 7.0]) == [2, 1, 2]  # order of input doesn't matter
    assert rank_with_ties([]) == []


@pytest.mark.parametrize("stat, key", [
    ("PASS YDS", YPA), ("COMP", YPA), ("PASS TD", YPA), ("REC", YPA), ("REC YDS", YPA),
    ("RUSH YDS", "opp_rushing_yards_per_game"), ("SCRIM YDS", "opp_total_offensive_yards_per_game"),
    ("ANY TD", "opp_total_points_per_game"), ("ATT", None), ("CAR", None), ("INT", None),
])
def test_stat_mapping(stat, key):
    assert config.DEF_STATS.get(stat) == key
    assert set(config.DEF_STATS) <= set(config.STATS)


def test_no_flag_types_never_flag():
    top = {"games": 12, YPA: (1, 5.0), "opp_rushing_yards_per_game": (1, 80.0)}
    for stat in ("ATT", "CAR", "INT"):
        assert defense_flag(stat, top) is False


@pytest.mark.parametrize("games, expected", [(3, None), (4, True), (12, True)])
def test_early_season(games, expected):
    assert defense_flag("PASS YDS", {"games": games, YPA: (1, 5.5)}) is expected


def test_rank_threshold():
    assert defense_flag("REC", {"games": 10, YPA: (5, 6.5)}) is True
    assert defense_flag("REC", {"games": 10, YPA: (6, 6.6)}) is False
    assert defense_flag("REC", None) is None  # no ranks (Statz failed)


def test_parse_def_ranks(caplog):
    with caplog.at_level(logging.ERROR):
        d = parse_def_ranks(SC["leaders"], SC["standings"], 2026, STADIUMS)
    assert "XYZ" not in d and "Nowhere Nomads" in caplog.text  # unmapped team: logged, dropped
    avg = sum([5.5, 7.9, 5.8, 6.0, 6.4, 6.4, 7.0, 8.0]) / 8  # every listed team, the unmapped one included
    assert d["PIT"]["games"] == 12 and d["PIT"][YPA] == (1, 5.5, avg, False)
    assert d["PIT"]["name"] == "Pittsburgh Steelers"
    assert d["GB"][YPA] == d["SF"][YPA] == (4, 6.4, avg, True)  # tie shares a rank
    assert d["WSH"]["games"] == 12  # 5-6-1 counts the tie; logo code WSH = the board's code
    assert d["SEA"]["games"] == 3 and defense_flag("PASS YDS", d["SEA"]) is None  # too early
    assert defense_flag("PASS YDS", d["KC"]) is True  # rank 3, 4 games


def test_last_season_fallback_is_too_early():
    d = parse_def_ranks(SC["leaders"], SC["standings"], 2027, STADIUMS)  # Statz still answers 2026
    assert all(v["games"] == 0 for v in d.values())
    assert defense_flag("PASS YDS", d["PIT"]) is None
