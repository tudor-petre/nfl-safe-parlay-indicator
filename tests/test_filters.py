from datetime import date, datetime, timezone

import pandas as pd
import pytest

from nfl_spi import config
from nfl_spi import filters as f
from nfl_spi.models import Game, TeamLine

SUN_ET = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)  # Sunday 1 pm ET
MON_NIGHT = datetime(2026, 12, 8, 1, 15, tzinfo=timezone.utc)  # Monday Dec 7, 8:15 pm ET


def game(away, home, p_away, p_home):
    return Game(game_id=1, week=13, kickoff=SUN_ET, final=False,
                away=TeamLine(abbr=away, name=away, projected_points=20, win_probability=p_away),
                home=TeamLine(abbr=home, name=home, projected_points=20, win_probability=p_home))


GAMES = [game("HOU", "PIT", 47.1, 52.9), game("MIA", "BUF", 15.0, 85.0), game("NYJ", "NE", None, None)]


@pytest.mark.parametrize("ratio, flag", [(0.6, True), (0.75, False), (1.2, False), (None, None)])
def test_usage_unstable(ratio, flag):
    assert f.usage_unstable(ratio, min_ratio=0.75) is flag


def test_short_week_uses_the_new_york_date():
    assert f.short_week(date(2026, 12, 3), SUN_ET, days=4) is True  # Thursday -> Sunday: 3 days
    assert f.short_week(date(2026, 11, 30), SUN_ET, days=4) is False  # Monday -> Sunday: 6 days
    assert f.short_week(date(2026, 12, 3), MON_NIGHT, days=4) is True  # Mon 8:15 pm ET is Dec 7: 4 days
    assert f.short_week(None, SUN_ET, days=4) is None


def test_blowout_risk():
    assert f.blowout_risk("BUF", GAMES, threshold=80) is True and f.blowout_risk("MIA", GAMES, threshold=80) is True
    assert f.blowout_risk("HOU", GAMES, threshold=80) is False
    assert f.blowout_risk("NYJ", GAMES, threshold=80) is None  # no win probabilities
    assert f.blowout_risk("SEA", GAMES, threshold=80) is None and f.blowout_risk("HOU", None, threshold=80) is None


def test_projection_short_per_stat_margin():
    assert f.projection_short(55.0, 50, margin=config.PROJECTION_MARGIN["REC YDS"]) is True  # needs 60
    assert f.projection_short(60.0, 50, margin=10) is False
    assert f.projection_short(4.2, 3, margin=config.PROJECTION_MARGIN["REC"]) is False  # needs 4
    assert f.projection_short(None, 3, margin=1) is None and f.projection_short(float("nan"), 3, margin=1) is None


def test_td_legs_use_a_zero_margin():
    assert config.PROJECTION_MARGIN["ANY TD"] == config.PROJECTION_MARGIN["PASS TD"] == 0
    assert config.PROJECTION_MARGIN["INT"] == 1  # interceptions aren't TD legs
    assert f.projection_short(0.8, 1, margin=config.PROJECTION_MARGIN["ANY TD"]) is True  # projected under 1 TD
    assert f.projection_short(1.9, 1, margin=config.PROJECTION_MARGIN["PASS TD"]) is False


def test_injury_flag_covers_reserve_lists():
    hide = config.INJURY_HIDE
    assert f.injury_flagged("Questionable", False, hide) and f.injury_flagged("Injured reserve", True, hide)
    assert not f.injury_flagged("Healthy", False, hide)
    assert not f.injury_flagged("Injured reserve", True, ("Out",))  # reserve only hidden when asked


def row(**kw):
    base = dict(team="HOU", opponent="PIT", kickoff=SUN_ET, stat="REC", line=3, usage_ratio=1.0, previous_game=date(2026, 11, 29),
                projection=5.0, injury="Healthy", injury_reserve=False, team_mismatch=False, statz_team="HOU",
                game_id="g1", edge_adj=0.05)
    return {**base, **kw}


def flagged(rows, weather=None, defense=None):
    return f.add_flags(pd.DataFrame(rows), games=GAMES, usage_min_ratio=config.USAGE_MIN_RATIO,
                       short_week_days=config.SHORT_WEEK_DAYS, blowout_threshold=config.BLOWOUT_WIN_PROB,
                       projection_margin=config.PROJECTION_MARGIN, injury_hide=config.INJURY_HIDE, weather=weather,
                       defense=defense)


CALM = {"roof": "open", "wind": 5.0, "precip": 0.0, "snow": 0.0, "temp": 40.0, "error": None}


def test_add_flags_text_known_unknown_and_team_mismatch():
    df = flagged(weather={"g1": CALM}, rows=[
        row(),
        row(usage_ratio=0.5, injury="Questionable", team="BUF"),
        row(usage_ratio=None, projection=None, team="NYJ", team_mismatch=True, statz_team="NE"),
    ])
    assert df.flag_text.tolist() == [
        "",
        "usage, blowout, injury",
        "usage?, blowout?, proj<line?, team? Statz has NE",
    ]


def test_apply_filters_hides_only_true_flags():
    df = flagged([row(), row(usage_ratio=0.5), row(usage_ratio=None)])
    assert len(f.apply_filters(df, {"usage"})) == 2  # the unknown (None) row stays
    assert len(f.apply_filters(df, set())) == 3


def test_injury_column_is_kept_whatever_the_filter():
    df = flagged([row(), row(injury="Out")])
    shown = f.apply_filters(df, {"injury"})
    assert shown.injury.tolist() == ["Healthy"]  # the Out row is hidden, the column stays
    assert "injury" in f.apply_filters(df, set()).columns


def test_best_leg_per_game():
    df = pd.DataFrame([row(game_id="g1", edge_adj=0.02), row(game_id="g1", edge_adj=0.07), row(game_id="g2", edge_adj=None)])
    assert f.best_leg_per_game(df, "edge_adj").tolist() == [False, True, False]


def test_weather_flag_text_columns_and_filter():
    weather = {"windy": {**CALM, "wind": 22.0}, "roof": {**CALM, "roof": "retractable"}, "calm": CALM}
    df = flagged([row(game_id="windy"), row(game_id="windy", stat="RUSH YDS", projection=50.0), row(game_id="roof"),
                  row(game_id="calm"), row(game_id="unknown")], weather)
    assert df.flag_weather.map(f.flag_state).tolist() == [True, False, None, False, None]
    assert df.flag_text.tolist() == ["weather", "", "weather?", "", "weather?"]
    assert df.weather_wind.tolist()[:1] == [22.0]
    assert f.apply_filters(df, {"weather"}).game_id.tolist() == ["windy", "roof", "calm", "unknown"]


def test_defense_flag_columns_text_and_filter():
    defense = {"PIT": {"games": 12, "name": "Pittsburgh Steelers", "opp_yards_per_pass_attempt": (1, 5.5, 7.2, False),
                       "opp_rushing_yards_per_game": (20, 130.0, 115.0, True)},
               "SEA": {"games": 3, "opp_yards_per_pass_attempt": (2, 5.8, 7.2, False)}}
    df = flagged([row(), row(stat="RUSH YDS", projection=50.0), row(stat="ATT", projection=40.0),
                  row(opponent="SEA"), row(opponent="NYJ")], weather={"g1": CALM}, defense=defense)
    assert df.flag_defense.map(f.flag_state).tolist() == [True, False, False, None, None]
    assert df.def_rank.tolist()[:2] == [1, 20] and pd.isna(df.def_stat.iloc[2])
    assert df.def_avg.tolist()[:2] == [7.2, 115.0] and df.def_tied.tolist()[:2] == [False, True]
    assert df.def_name.tolist()[0] == "Pittsburgh Steelers"
    assert df.flag_text.tolist() == ["tough D", "", "", "", ""]  # too early / no ranks: no text
    assert f.apply_filters(df, {"defense"}).opponent.tolist() == ["PIT", "PIT", "SEA", "NYJ"]
