"""Leg settlement and the old single-pick log (history: nothing new is logged to it)."""

from datetime import datetime, timezone

import pandas as pd

from nfl_spi import picks as pk

NOW = datetime(2026, 12, 6, 15, tzinfo=timezone.utc)
ROW = {"player": "Ezra Hale", "team": "HOU", "statz_team": "HOU", "opponent": "PIT", "statz_slug": "ezra-hale-101",
       "game_id": "nfl-hou-pit-2026-12-06", "kickoff": pd.Timestamp("2026-12-07T01:20:00Z"), "stat": "REC YDS",
       "line": 4, "ask": 0.82, "price_source": "book", "fill_price": 0.83, "fee": 0.0155, "cost": 0.8455,
       "p_raw": 1.0, "p_adj": 0.905, "edge_raw": 0.1545, "edge_adj": 0.0595, "comfort": 61.0, "streak": 11,
       "streak_season": 9, "hits": 11, "games": 11, "flag_text": "usage", "injury": "Healthy", "dnp_rule": "LFMP",
       "market_slug": "m1", "market_url": "u"}


def pick_row(**kw):
    """A row of the old single-pick log, as it was logged."""
    return {**ROW, "logged_at": NOW.isoformat(), "game_date": "2026-12-06", "kickoff": ROW["kickoff"].isoformat(),
            "flags": "usage", "status": pk.PENDING, "settled_by": "", "note": "", **kw}


def test_csv_round_trip(tmp_path):
    path = tmp_path / "picks.csv"
    pk.save_picks(pd.DataFrame([pick_row(), pick_row(market_slug="m2")]), path)
    df = pk.load_picks(path)
    assert len(df) == 2 and list(df.columns) == pk.COLUMNS
    assert df.cost.tolist() == [0.8455, 0.8455] and (df.status == pk.PENDING).all()


def test_missing_log_is_empty(tmp_path):
    assert pk.load_picks(tmp_path / "none.csv").empty


# --- settlement ---

import json as _json
from pathlib import Path

import pytest

from nfl_spi.sources.statz_nfl import parse_team_grid

FX = Path(__file__).parent / "fixtures" / "statz"
GRIDS = {s: parse_team_grid(_json.loads((FX / f"grid_hou_{s}.json").read_text())["structuredContent"], "HOU", s)
         for s in ("rushing_yards", "receiving_yards", "receptions")}
WR = next(slug for slug, r in GRIDS["receiving_yards"].rows.items() if r.name == "Ezra Hale")
REC = GRIDS["receiving_yards"]
LATEST = REC.games[0].date.isoformat()  # Ezra Hale: 133 rec yds, 0 rush yds
MISSED = REC.games[8].date.isoformat()  # a game he has no figure for


def market(yes, status="MARKET_STATUS_RESOLVED"):
    return {"slug": "m1", "status": status, "outcomePrices": _json.dumps([str(yes), str(1 - yes)])}


@pytest.mark.parametrize("yes, status, pnl", [(1, "hit", 1 - 0.8), (0, "miss", -0.8), (0.37, "void", 0.37 - 0.8)])
def test_from_polymarket(yes, status, pnl):
    out = pk.from_polymarket(market(yes), 0.8)
    assert (out["status"], out["settled_by"]) == (status, "polymarket") and out["pnl"] == pytest.approx(pnl)


def test_unresolved_market_does_not_settle():
    assert pk.from_polymarket(market(1, status="MARKET_STATUS_OPEN"), 0.8) is None
    assert pk.from_polymarket(None, 0.8) is None


def spick(stat="REC YDS", line=100, day=LATEST, cost=0.8):
    return {"stat": stat, "line": line, "game_date": day, "statz_slug": WR, "cost": cost}


def test_from_statz_figure_settles_hit_or_miss():
    hit = pk.from_statz(spick(line=100), GRIDS)
    assert (hit["status"], hit["actual"], hit["settled_by"]) == ("hit", 133, "statz") and hit["pnl"] == pytest.approx(0.2)
    assert pk.from_statz(spick(line=140), GRIDS)["status"] == "miss"
    assert pk.from_statz(spick(stat="SCRIM YDS", line=133), GRIDS)["actual"] == 133  # 0 rushing + 133 receiving


def test_from_statz_blank_stays_pending_and_unknown_game_waits():
    blank = pk.from_statz(spick(day=MISSED), GRIDS)
    assert blank["status"] == "pending" and "did he play" in blank["note"]  # never guessed as a void
    assert pk.from_statz(spick(day="2026-12-06"), GRIDS) is None  # Statz doesn't have the game yet


def test_leg_without_a_price_has_no_pnl():
    assert pk.from_polymarket(market(1), None)["pnl"] is None  # a manual combo leg: no price, no per-leg P&L
    assert pk.from_polymarket(market(0.37), float("nan"))["settlement_px"] == pytest.approx(0.37)
    assert pk.from_statz(spick(line=100, cost=float("nan")), GRIDS)["pnl"] is None
    assert pk.manual("void", None)["pnl"] is None and pk.manual("hit", None)["pnl"] is None


def test_manual():
    assert pk.manual("hit", 0.8)["pnl"] == pytest.approx(0.2)
    assert pk.manual("void", 0.8)["pnl"] == 0.0 and pk.manual("void", 0.8, 0.6)["pnl"] == pytest.approx(-0.2)
    with pytest.raises(ValueError):
        pk.manual("push", 0.8)


def test_summary_and_calibration():
    df = pd.DataFrame({"status": ["hit", "hit", "miss", "void", "pending"], "cost": [0.8, 0.9, 0.7, 0.8, 0.8],
                       "pnl": [0.2, 0.1, -0.7, 0.0, None], "p_adj": [0.9, 0.86, 0.83, 0.9, 0.9]})
    s = pk.summary(df)
    assert (s["hits"], s["misses"], s["voids"], s["pending"]) == (2, 1, 1, 1)
    assert s["hit_rate"] == pytest.approx(2 / 3) and s["staked"] == pytest.approx(2.4)
    assert s["pnl"] == pytest.approx(-0.4) and s["pnl_per_dollar"] == pytest.approx(-0.4 / 2.4)
    cal = pk.calibration(df, "p_adj").set_index("bucket")
    assert cal.loc["80–85", "picks"] == 1 and cal.loc["85–90", "actual"] == 1.0 and cal.loc["90–95", "picks"] == 1


# --- settle_pending end to end (Polymarket and Statz faked) ---


def logged(tmp_path, **kw):
    path = tmp_path / "picks.csv"
    pk.save_picks(pd.DataFrame([pick_row(statz_slug=WR, game_date=LATEST, kickoff=f"{LATEST}T18:00:00+00:00", **kw)]), path)
    return path


AFTER = datetime(2026, 12, 8, tzinfo=timezone.utc)


def fake(monkeypatch, yes=None, statz_line_grids=GRIDS, fail=False):
    def fetch_event(gid):
        if fail:
            raise ConnectionError("gateway down")
        return {"markets": [market(yes, "MARKET_STATUS_RESOLVED" if yes is not None else "MARKET_STATUS_OPEN")]}

    async def grids(picks):
        return {"HOU": statz_line_grids}

    monkeypatch.setattr(pk, "fetch_event", fetch_event)
    monkeypatch.setattr(pk, "_statz_grids", grids)


def test_settle_pending_uses_polymarket_first(tmp_path, monkeypatch):
    path = logged(tmp_path)
    fake(monkeypatch, yes=0)  # Polymarket says miss although Statz would say hit (line 4, 133 yds)
    assert pk.settle_pending(path, AFTER) == (1, {})
    p = pk.load_picks(path).iloc[0]
    assert (p.status, p.settled_by) == ("miss", "polymarket") and p.pnl == pytest.approx(-0.8455)


def test_statz_settles_until_polymarket_resolves_then_is_replaced(tmp_path, monkeypatch):
    path = logged(tmp_path)
    fake(monkeypatch, yes=None)  # not resolved yet
    pk.settle_pending(path, AFTER)
    assert tuple(pk.load_picks(path).iloc[0][["status", "settled_by"]]) == ("hit", "statz")
    fake(monkeypatch, yes=0)
    assert pk.settle_pending(path, AFTER)[0] == 1
    assert tuple(pk.load_picks(path).iloc[0][["status", "settled_by"]]) == ("miss", "polymarket")


def test_nothing_settles_before_kickoff_or_on_errors(tmp_path, monkeypatch):
    path = logged(tmp_path)
    fake(monkeypatch, yes=1)
    before = datetime.fromisoformat(f"{LATEST}T12:00:00+00:00")  # kickoff is 18:00 UTC that day
    assert pk.settle_pending(path, before) == (0, {})
    fake(monkeypatch, fail=True, statz_line_grids={})
    n, errors = pk.settle_pending(path, AFTER)
    assert n == 0 and "Polymarket nfl-hou-pit-2026-12-06" in errors and pk.load_picks(path).iloc[0].status == "pending"


def test_settle_by_hand(tmp_path):
    path = logged(tmp_path)
    row = pk.settle_by_hand("m1", "void", 0.5, path, AFTER)
    assert (row["status"], row["settled_by"]) == ("void", "manual") and row["pnl"] == pytest.approx(0.5 - 0.8455)
    with pytest.raises(KeyError):
        pk.settle_by_hand("nope", "hit", path=path)
