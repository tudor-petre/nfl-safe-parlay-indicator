"""Pick log: freezing a leg, the CSV round trip, no double logging."""

from datetime import datetime, timezone

import pandas as pd

from nfl_spi import picks as pk

NOW = datetime(2026, 12, 6, 15, tzinfo=timezone.utc)
ROW = {"player": "Ezra Hale", "team": "HOU", "statz_team": "HOU", "opponent": "PIT", "statz_slug": "ezra-hale-101",
       "game_id": "nfl-hou-pit-2026-12-06", "kickoff": pd.Timestamp("2026-12-07T01:20:00Z"), "stat": "REC YDS",
       "line": 4, "ask": 0.82, "price_source": "book", "fill_price": 0.83, "fee": 0.0155, "cost": 0.8455,
       "p_raw": 1.0, "p_adj": 0.905, "edge_raw": 0.1545, "edge_adj": 0.0595, "comfort": 61.0, "streak": 11,
       "streak_season": 9, "hits": 11, "games": 11, "flag_text": "usage", "injury": "Healthy", "dnp_rule": "LFMP",
       "market_slug": "m1", "market_url": "u", "recent": [1, 2]}


def test_new_pick_freezes_price_and_context():
    p = pk.new_pick(ROW, NOW)
    assert (p["cost"], p["price_source"], p["fill_price"], p["p_adj"], p["flags"]) == (0.8455, "book", 0.83, 0.905, "usage")
    assert p["game_date"] == "2026-12-06"  # 01:20 UTC on the 7th is Sunday night in New York
    assert p["status"] == pk.PENDING and p["logged_at"] == NOW.isoformat()
    assert "recent" not in p  # only the logged columns


def test_csv_round_trip_and_no_duplicates(tmp_path):
    path = tmp_path / "picks.csv"
    assert pk.append_pick(pk.new_pick(ROW, NOW), path)
    assert not pk.append_pick(pk.new_pick(ROW, NOW), path)  # same market: refused, file unchanged
    assert pk.append_pick(pk.new_pick({**ROW, "market_slug": "m2"}, NOW), path)
    df = pk.load_picks(path)
    assert len(df) == 2 and list(df.columns) == pk.COLUMNS
    assert df.cost.tolist() == [0.8455, 0.8455] and (df.status == pk.PENDING).all()


def test_missing_log_is_empty(tmp_path):
    assert pk.load_picks(tmp_path / "none.csv").empty
