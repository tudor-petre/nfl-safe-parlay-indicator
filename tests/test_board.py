import time
from datetime import datetime, timezone

import pandas as pd


import nfl_spi.board as bd
from tests.conftest import BEFORE, FakeStatz, HOU_PIT, LEAGUE, parse_games, sc
from nfl_spi import config

DEFAULTS = dict(min_streak=config.MIN_STREAK, min_season=config.MIN_STREAK_SEASON, max_price=config.MAX_PRICE,
                stats=config.STATS, date=None, rank_by="edge_adj")


def ranked(b):
    return bd.filter_and_rank(b.score(), **DEFAULTS)


# --- which games belong to the week ---


def test_week_events_match_statz_games_by_teams_and_date():
    games = parse_games(sc("games_upcoming"))
    got = bd.week_events(LEAGUE["events"], games, BEFORE)
    assert list(got) == ["nfl-was-ten-2026-12-06", "nfl-gb-no-2026-12-06", "nfl-sf-nyg-2026-12-06", "nfl-jax-chi-2026-12-06"]
    assert got["nfl-was-ten-2026-12-06"][:2] == ("WSH", "TEN")  # Polymarket "was" is Statz "WSH"


def test_week_events_skip_games_already_started():
    games = parse_games(sc("games_upcoming"))
    assert bd.week_events(LEAGUE["events"], games, datetime(2026, 12, 6, 18, 30, tzinfo=timezone.utc)) == {}


# --- loading ---


def test_board_loads_every_game_in_kickoff_order(fake_sources):
    b = bd.build_board(background=False, now=BEFORE)
    assert b.done and b.sources == {"Polymarket": None, "Statz": None} and b.week == 13
    assert list(b.game_status) == [*list(bd.week_events(LEAGUE["events"], b.games, BEFORE))[:4], HOU_PIT]
    assert set(b.game_status.values()) == {"loaded"}
    assert len(b.matches) == 12 and b.unmatched == []
    assert "grid PIT rushing_yards" in b.errors  # a missing grid is a per-item error, not a failed board


def test_a_failed_game_is_marked_and_the_rest_still_load(fake_sources, monkeypatch):
    real = bd.fetch_props

    def flaky(slugs, client=None, now=None):
        if slugs == ["nfl-gb-no-2026-12-06"]:
            raise ConnectionError("gateway reset")
        return real(slugs, client, now)

    monkeypatch.setattr(bd, "fetch_props", flaky)
    b = bd.build_board(background=False, now=BEFORE)
    assert b.game_status["nfl-gb-no-2026-12-06"] == "error: ConnectionError: gateway reset"
    assert b.game_status[HOU_PIT] == "loaded" and len(b.matches) == 12


def test_statz_down_is_a_red_source_with_no_rows(fake_sources, monkeypatch):
    monkeypatch.setattr(FakeStatz, "fail_games", True)
    b = bd.build_board(background=False, now=BEFORE)
    assert b.done and b.sources["Statz"] == "ConnectionError: statz down" and b.matches == []


def test_polymarket_down_is_a_red_source_with_no_rows(fake_sources, monkeypatch):
    def down(client):
        raise ConnectionError("no route")

    monkeypatch.setattr(bd, "list_events", down)
    b = bd.build_board(background=False, now=BEFORE)
    assert b.sources["Polymarket"] == "ConnectionError: no route" and b.matches == []


def test_background_load_returns_at_once_and_finishes(fake_sources):
    b = bd.build_board(now=BEFORE)  # background thread
    for _ in range(200):
        if b.done:
            break
        time.sleep(0.01)
    assert b.done and len(b.matches) == 12


# --- scoring, filters, ranking ---


def test_rows_have_an_injury_status_and_default_filters(fake_sources):
    b = bd.build_board(background=False, now=BEFORE)
    df = b.score()
    assert df.injury.notna().all() and set(df.injury) == {"Healthy"}
    r = ranked(b)
    # streak >= 8, >= 4 of them this season, best ask <= 0.95; ranked by edge at the event ask
    assert [(x.player, x.stat, x.line) for x in r.itertuples()] == [
        ("Rowan Pike", "PASS TD", 1), ("Ezra Hale", "REC YDS", 4), ("Rowan Pike", "PASS YDS", 125)]
    assert r.edge_adj.tolist() == sorted(r.edge_adj, reverse=True)


def test_game_day_and_this_season_filters(fake_sources):
    b = bd.build_board(background=False, now=BEFORE)
    assert len(bd.filter_and_rank(b.score(), **{**DEFAULTS, "date": "2026-12-06"})) == 3  # HOU-PIT: Sunday night ET
    assert len(bd.filter_and_rank(b.score(), **{**DEFAULTS, "date": "2026-12-07"})) == 0  # 01:20 UTC Monday
    assert len(bd.filter_and_rank(b.score(), **{**DEFAULTS, "min_season": 10})) == 1  # only 11-this-season PASS YDS


def test_out_player_ranks_last(fake_sources):
    b = bd.build_board(background=False, now=BEFORE)
    df = b.score()
    df.loc[df.stat == "PASS TD", "injury"] = "Out"
    r = bd.filter_and_rank(df, **DEFAULTS)
    assert r.stat.tolist()[-1] == "PASS TD"


# --- refreshes and order books ---


def test_stop_loads_no_more_games(fake_sources, monkeypatch):
    holder = {}
    real = bd.fetch_props

    def stop_after_first(slugs, client=None, now=None):
        holder["board"].stop()  # a newer refresh arrives while the first game loads
        return real(slugs, client, now)

    monkeypatch.setattr(bd, "fetch_props", stop_after_first)
    b = bd.Board(week=None, fetched_at=BEFORE)
    holder["board"] = b
    import asyncio
    asyncio.run(bd._load(b, None, None, BEFORE))
    statuses = list(b.game_status.values())
    assert statuses[0] == "loaded" and set(statuses[1:]) == {"stopped (newer refresh)"} and b.done


def test_opened_leg_book_is_read_once(fake_sources):
    b = bd.build_board(background=False, now=BEFORE)
    b.ensure_book("m1")
    b.ensure_book("m1")
    assert fake_sources == ["m1"]


def test_open_meteo_down_still_loads_the_board_with_weather_unknown(fake_sources, monkeypatch):
    import httpx

    from nfl_spi.filters import weather_flag
    from nfl_spi.sources import open_meteo

    def down(req):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(bd, "game_weather", lambda eg: open_meteo.game_weather(
        eg, httpx.Client(transport=httpx.MockTransport(down))))
    b = bd.build_board(background=False, now=BEFORE)
    assert b.done and b.game_status[HOU_PIT] == "loaded" and len(b.matches) == 12
    assert b.weather[HOU_PIT]["error"].startswith("Open-Meteo")  # PIT: open-air
    assert weather_flag("PASS YDS", b.weather[HOU_PIT]) is None


def test_min_hit_rate_filter_boundaries():
    rates = [0.7, 0.696, 1.0, 14 / 20, None]  # 0.696 shows as "70%" but is below 70%
    df = pd.DataFrame({"streak": 9, "streak_season": 5, "ask": 0.9, "stat": "REC", "date": "2026-12-13",
                       "injury": "Healthy", "edge_adj": [0.05, 0.04, 0.03, 0.02, 0.01], "hit_rate": rates})
    kept = lambda m: bd.filter_and_rank(df, **{**DEFAULTS, "min_hit_rate": m}).hit_rate.tolist()
    assert len(kept(None)) == 5  # off: hides nothing
    assert kept(0.7) == [0.7, 1.0, 0.7]  # exactly 70% stays (7/10 and 14/20), 69.6% and no rate go
    assert kept(1.0) == [1.0]
