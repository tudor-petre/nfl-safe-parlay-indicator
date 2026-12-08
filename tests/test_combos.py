"""Combo checker math, settlement and the combo log. Numbers worked out by hand in the comments.
Statz data is synthetic (tests/fixtures/statz); the Polymarket market is the real fixture, renamed."""

import json
from datetime import date, datetime, timezone

import pandas as pd
import pytest

import nfl_spi.combos as cb
from nfl_spi.models import Injury, StatzPlayer
from nfl_spi.picks import HIT, MISS, PENDING, VOID
from nfl_spi.sources.statz_nfl import parse_games, parse_team_grid
from tests.conftest import EVENT, sc

NOW = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def leg(p_adj=0.9, team="HOU", opp="PIT", day="2026-12-06", status=PENDING, lfmp=None, player=None):
    return {"p_adj": p_adj, "team": team, "opponent": opp, "game_date": day, "status": status, "lfmp": lfmp,
            "player": player or f"{team} player {p_adj}"}


# --- fair multiplier and checker ---


def test_fair_multiplier_is_one_over_product_of_p_adj():
    legs = [leg(0.90), leg(0.80, "BUF", "NE"), leg(0.95, "DAL", "SEA", "2026-12-07")]
    assert cb.p_all(legs) == pytest.approx(0.684)  # 0.9 x 0.8 x 0.95
    assert cb.fair_multiplier(legs) == pytest.approx(1 / 0.684)  # 1.4620


def test_missing_p_adj_gives_no_fair_number():
    legs = [leg(0.90), leg(None, "BUF", "NE")]
    assert cb.p_all(legs) is None and cb.fair_multiplier(legs) is None
    assert cb.fair_multiplier([leg(float("nan"))]) is None  # blank in the CSV loads as NaN
    assert cb.fair_multiplier([]) is None


def test_checker_ev_per_dollar():
    # P = 0.9 x 0.8 = 0.72; quoted 1.5x -> EV per $1 = 0.72 x 1.5 - 1 = +0.08; fair = 1 / 0.72 = 1.3889
    out = cb.check([leg(0.90), leg(0.80, "BUF", "NE")], 1.5)
    assert out["p_all"] == pytest.approx(0.72) and out["ev_per_dollar"] == pytest.approx(0.08)
    assert out["fair_multiplier"] == pytest.approx(1.388889) and out["same_game"] == [] and not out["rough"]
    assert cb.check([leg(0.90), leg(0.80, "BUF", "NE")], 1.2)["ev_per_dollar"] == pytest.approx(-0.136)  # 0.864 - 1
    assert cb.check([leg(0.90), leg(None, "BUF", "NE")], 1.5)["ev_per_dollar"] is None


def test_qb_and_wr_of_one_game_make_the_numbers_rough():
    # QB HOU and a PIT receiver in the same game: either side of the game counts
    out = cb.check([leg(0.9, "HOU", "PIT", player="Rowan Pike"), leg(0.8, "PIT", "HOU", player="Vito Jarrow")], 2.0)
    assert out["same_game"] == ["2026-12-06:HOU-PIT"] and out["rough"] and out["same_player"] == []
    # the same player twice (REC and REC YDS): called out on its own
    two = cb.check([leg(0.9, player="Ezra Hale"), leg(0.85, player="Ezra Hale")], 2.0)
    assert two["same_player"] == ["Ezra Hale"] and two["rough"]
    # same teams a week later is another game
    assert cb.same_game([leg(), leg(day="2026-12-13")]) == []


def test_board_leg_game_day_is_its_new_york_date():
    # HOU @ PIT kicks off 01:20 UTC on Dec 7 = Sunday night Dec 6 in New York
    assert cb.game_date({"kickoff": "2026-12-07T01:20:00+00:00"}) == "2026-12-06"
    assert cb.game_date({"date": "2026-12-06", "kickoff": "x"}) == "2026-12-06"  # board rows carry `date`


# --- settlement ---


@pytest.mark.parametrize("statuses, lfmps, expected", [
    ([HIT, HIT, HIT], [None] * 3, (cb.WON, 40.0, 30.0)),           # $10 x 4.0 = $40, P&L +30
    ([HIT, MISS, HIT], [None] * 3, (cb.LOST, 0.0, -10.0)),
    ([MISS, PENDING, VOID], [None] * 3, (cb.LOST, 0.0, -10.0)),    # one miss settles it at 0, whatever else
    ([HIT, PENDING, HIT], [None] * 3, (PENDING, None, None)),      # e.g. waiting on Monday night
    ([HIT, VOID, HIT], [None] * 3, (cb.REVIEW, None, None)),       # inactive player, LFMP not confirmed
    ([HIT, VOID, HIT], [None, 0.62, None], (cb.LFMP_SETTLED, 24.8, 14.8)),  # 10 x 4 x 0.62 = 24.80
    ([VOID, VOID, HIT], [0.5, 0.8, None], (cb.LFMP_SETTLED, 16.0, 6.0)),    # 40 x 0.5 x 0.8 = 16
    ([VOID, VOID, HIT], [0.5, None, None], (cb.REVIEW, None, None)),
    ([HIT, VOID, PENDING], [None, 0.6, None], (PENDING, None, None)),
])
def test_combo_outcome(statuses, lfmps, expected):
    out = cb.outcome(10.0, 4.0, [leg(status=s, lfmp=x) for s, x in zip(statuses, lfmps)])
    assert out["status"] == expected[0]
    assert out["payout"] == (pytest.approx(expected[1]) if expected[1] is not None else None)
    assert out["pnl"] == (pytest.approx(expected[2]) if expected[2] is not None else None)


def test_summary_roi_over_settled_combos_only():
    combos = pd.DataFrame({"status": [cb.WON, cb.LOST, cb.LFMP_SETTLED, cb.REVIEW, PENDING],
                           "cost": [10.0, 20.0, 10.0, 5.0, 5.0], "payout": [40.0, 0.0, 24.8, None, None]})
    s = cb.summary(combos)
    # settled cost 40, payout 64.8 -> P&L +24.8, ROI 0.62
    assert (s["won"], s["lost"], s["lfmp"], s["review"], s["pending"]) == (1, 1, 1, 1, 1)
    assert s["cost"] == 40 and s["payout"] == pytest.approx(64.8) and s["pnl"] == pytest.approx(24.8)
    assert s["roi"] == pytest.approx(0.62)
    assert cb.summary(combos.iloc[3:])["roi"] is None


def test_calibration_merges_combo_legs_and_single_picks_with_a_source_filter():
    combo_legs = pd.DataFrame({"status": [HIT, MISS, VOID, PENDING], "p_adj": [0.92, 0.91, 0.93, 0.94],
                               "p_raw": [1.0, 1.0, 1.0, 1.0]})
    single = pd.DataFrame({"status": [HIT, HIT], "p_adj": [0.93, 0.86], "p_raw": [1.0, 1.0]})
    rows = cb.leg_calibration(combo_legs, single, "p_adj").set_index("bucket")
    assert rows.loc["90–95", "picks"] == 3 and rows.loc["90–95", "actual"] == pytest.approx(2 / 3)  # void, pending out
    assert rows.loc["85–90", "picks"] == 1
    combo_only = cb.leg_calibration(combo_legs, single, "p_adj", "combo").set_index("bucket")
    assert combo_only.loc["90–95", "picks"] == 2 and combo_only.loc["85–90", "picks"] == 0
    assert cb.leg_calibration(combo_legs, single, "p_adj", "single").set_index("bucket").loc["90–95", "picks"] == 1


# --- the CSV log ---

BOARD_LEG = {"game_id": "nfl-hou-pit-2026-12-06", "date": "2026-12-06", "kickoff": "2026-12-07T01:20:00+00:00",
             "player": "Ezra Hale", "statz_slug": "ezra-hale-109", "team": "HOU", "statz_team": "HOU", "opponent": "PIT",
             "stat": "REC YDS", "line": 4, "ask": 0.82, "fee": 0.0162, "cost": 0.8362, "p_raw": 1.0, "p_adj": 0.905,
             "edge_raw": 0.164, "edge_adj": 0.069, "streak": 11, "streak_season": 9, "hits": 11, "games": 11,
             "flag_text": "usage", "injury": "Healthy", "dnp_rule": "LFMP", "market_slug": "m-hale", "market_url": "u"}
MANUAL_LEG = {**BOARD_LEG, "player": "Rowan Pike", "statz_slug": "rowan-pike-102", "stat": "PASS YDS", "line": 200,
              "ask": None, "fee": None, "cost": None, "edge_raw": None, "edge_adj": None, "game_date": "2026-12-06",
              "market_slug": "", "market_url": "", "flag_text": "manual"}


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "COMBOS_DIR", tmp_path)
    return tmp_path


def test_log_edit_and_delete_a_combo(scratch):
    cid = cb.add_combo([(BOARD_LEG, "board"), (MANUAL_LEG, "manual")], 10.0, 3.5, NOW, now=NOW)
    combos, legs = cb.load()
    c = combos.iloc[0]
    assert (c.combo_id, c.cost, c.multiplier, c.status) == (cid, 10.0, 3.5, PENDING)
    assert list(legs.leg_no) == [1, 2] and list(legs.source) == ["board", "manual"]
    assert legs.iloc[0]["flags"] == "usage" and legs.iloc[0].p_adj == pytest.approx(0.905) and pd.isna(legs.iloc[1].ask)
    assert legs.iloc[0].game_date == "2026-12-06"  # from the board row's New York date

    cb.edit_combo(cid, cost=12.0, note="typo fixed", now=NOW)
    assert cb.load()[0].iloc[0][["cost", "multiplier", "note"]].tolist() == [12.0, 3.5, "typo fixed"]
    with pytest.raises(ValueError):
        cb.edit_combo(cid, multiplier=0.9)
    with pytest.raises(ValueError):
        cb.remove_leg(cid, 2)  # would leave one leg
    with pytest.raises(KeyError):
        cb.remove_leg(cid, 9)
    cb.add_leg(cid, {**MANUAL_LEG, "line": 250}, "manual", now=NOW)
    cb.remove_leg(cid, 2, now=NOW)
    assert list(cb.load()[1].leg_no) == [1, 3]
    cb.delete_combo(cid, now=NOW)
    combos, legs = cb.load()
    assert combos.empty and legs.empty
    with pytest.raises(KeyError):
        cb.delete_combo(cid)


def test_combo_needs_two_legs_and_sane_money(scratch):
    with pytest.raises(ValueError):
        cb.add_combo([(BOARD_LEG, "board")], 10.0, 2.0, NOW)
    with pytest.raises(ValueError):
        cb.add_combo([(BOARD_LEG, "board"), (MANUAL_LEG, "manual")], 0, 2.0, NOW)


def fake_settle(statuses, px=None):
    def settle_legs(legs, now):
        legs = legs.copy()
        for n, s in statuses.items():
            legs.loc[legs.leg_no == n, "status"] = s
            if s == VOID:
                legs.loc[legs.leg_no == n, "settlement_px"] = px
        return legs, len(statuses), {}
    return settle_legs


def test_void_leg_waits_for_a_confirmed_lfmp(scratch, monkeypatch):
    cid = cb.add_combo([(BOARD_LEG, "board"), (MANUAL_LEG, "manual")], 10.0, 3.0, NOW, now=NOW)
    # Hale hit; Pike inactive: Polymarket resolved his market at 0.57
    monkeypatch.setattr(cb.picks, "settle_legs", fake_settle({1: HIT, 2: VOID}, px=0.57))
    assert cb.settle_pending(NOW) == (2, {})
    combos, legs = cb.load()
    assert combos.iloc[0].status == cb.REVIEW  # the market's price is only a suggestion
    assert legs.iloc[1].settlement_px == pytest.approx(0.57) and pd.isna(legs.iloc[1].lfmp)
    with pytest.raises(ValueError):
        cb.set_lfmp(cid, 1, 0.5)  # leg 1 hit: not a void
    with pytest.raises(ValueError):
        cb.set_lfmp(cid, 2, 1.5)
    cb.set_lfmp(cid, 2, 0.57, now=NOW)
    c = cb.load()[0].iloc[0]
    assert c.status == cb.LFMP_SETTLED and c.payout == pytest.approx(17.1) and c.pnl == pytest.approx(7.1)  # 10 x 3 x 0.57
    cb.set_lfmp(cid, 2, None, now=NOW)  # cleared: back to review
    assert cb.load()[0].iloc[0].status == cb.REVIEW


def test_leg_settled_by_hand(scratch):
    cid = cb.add_combo([(BOARD_LEG, "board"), (MANUAL_LEG, "manual")], 10.0, 3.0, NOW, now=NOW)
    cb.settle_leg_by_hand(cid, 1, HIT, now=NOW)
    legs = cb.load()[1]
    assert (legs.iloc[0].status, legs.iloc[0].settled_by) == (HIT, "manual") and legs.iloc[0].pnl == pytest.approx(1 - 0.8362)
    cb.settle_leg_by_hand(cid, 2, VOID, 0.4, now=NOW)  # a void by hand with a price confirms that LFMP
    c = cb.load()[0].iloc[0]
    assert c.status == cb.LFMP_SETTLED and c.payout == pytest.approx(12.0)  # 10 x 3 x 0.4
    assert pd.isna(cb.load()[1].iloc[1].pnl)  # manual leg: no price, no per-leg P&L
    cb.settle_leg_by_hand(cid, 2, MISS, now=NOW)
    assert cb.load()[0].iloc[0].status == cb.LOST and pd.isna(cb.load()[1].iloc[1].lfmp)
    with pytest.raises(ValueError):
        cb.settle_leg_by_hand(cid, 2, "push")


def test_view_lists_combos_newest_first_with_fair_multiplier_and_what_it_waits_on(scratch):
    a = cb.add_combo([(BOARD_LEG, "board"), ({**BOARD_LEG, "line": 10, "p_adj": 0.8}, "board")], 10.0, 2.0,
                     datetime(2026, 12, 4, tzinfo=timezone.utc), now=NOW)
    monday = {**MANUAL_LEG, "team": "DAL", "statz_team": "DAL", "opponent": "SEA", "game_date": "2026-12-07", "p_adj": None}
    b = cb.add_combo([(BOARD_LEG, "board"), (monday, "manual")], 5.0, 2.5, datetime(2026, 12, 5, tzinfo=timezone.utc), now=NOW)
    v = cb.view(*cb.load())
    assert [x["combo_id"] for x in v] == [b, a]
    assert v[1]["fair_multiplier"] == pytest.approx(1 / (0.905 * 0.8))
    assert v[1]["same_game"] == ["2026-12-06:HOU-PIT"] and v[1]["same_player"] == ["Ezra Hale"]
    assert v[0]["waiting_on"] == "2026-12-07" and v[0]["fair_multiplier"] is None  # manual leg without p


# --- manual legs ---

GAMES = parse_games(sc("games_upcoming"))
HALE = StatzPlayer(name="Ezra Hale", slug="ezra-hale-109", team="HOU")
GRIDS = {s: parse_team_grid(sc(f"grid_hou_{s}"), "HOU", s) for s in ("receiving_yards",)}
HALE_MARKET = {**next(m for m in EVENT["markets"] if m["slug"].endswith("recyd-tandel-gte10")),
               "metadata": {"playerName": "Ezra Hale"}}  # the real market, renamed to the synthetic player
HOU_PIT_EVENT = {"markets": [HALE_MARKET]}


def test_find_game_by_day_and_the_event_slug():
    g = cb.find_game(GAMES, "HOU", date(2026, 12, 6))  # kicks off 01:20 UTC Monday = Sunday night in New York
    assert (g.away.abbr, g.home.abbr) == ("HOU", "PIT") and cb.event_slug(g, date(2026, 12, 6)) == "nfl-hou-pit-2026-12-06"
    assert cb.find_game(GAMES, "HOU", date(2026, 12, 13)) is None
    wsh = cb.find_game(GAMES, "WSH", date(2026, 12, 6))
    assert cb.event_slug(wsh, date(2026, 12, 6)) == "nfl-was-ten-2026-12-06"  # Polymarket's code for Washington
    assert cb.find_game(GAMES, "KC", date(2026, 12, 4)).final  # a final game: no kickoff, taken on its week


def test_find_market_by_player_stat_and_line():
    assert cb.find_market(HOU_PIT_EVENT, HALE, "REC YDS", 10)["slug"].endswith("recyd-tandel-gte10")
    assert cb.find_market(HOU_PIT_EVENT, HALE, "REC YDS", 20) is None
    assert cb.find_market(HOU_PIT_EVENT, HALE, "REC", 10) is None


def test_manual_leg_before_kickoff_with_an_open_market_is_priced_like_a_board_leg():
    # REC YDS 10+: Ezra Hale's last 11 games all >= 10 (one 4 further back) -> priced at the market's 0.82 ask
    g = cb.find_game(GAMES, "HOU", date(2026, 12, 6))
    l = cb.manual_leg(HALE, g, date(2026, 12, 6), GRIDS, [], "nfl-hou-pit-2026-12-06", HALE_MARKET, "REC YDS", 10, NOW)
    assert (l["team"], l["opponent"], l["game_date"], l["kickoff"]) == ("HOU", "PIT", "2026-12-06", "2026-12-07T01:20:00+00:00")
    assert l["market_slug"] == HALE_MARKET["slug"] and l["ask"] == pytest.approx(0.82) and l["dnp_rule"] == "LFMP"
    assert l["p_raw"] == 1.0 and l["p_adj"] is not None and l["edge_adj"] == pytest.approx(l["p_adj"] - l["cost"])
    assert l["injury"] == "Healthy" and l["flag_text"] == "manual"


def test_manual_leg_without_a_market_has_p_but_no_price():
    g = cb.find_game(GAMES, "HOU", date(2026, 12, 6))
    l = cb.manual_leg(HALE, g, date(2026, 12, 6), GRIDS, None, "nfl-hou-pit-2026-12-06", None, "REC YDS", 10, NOW)
    assert l["p_adj"] is not None and l["ask"] is None and l["cost"] is None and l["edge_adj"] is None
    assert l["market_slug"] == "" and "no Polymarket market" in l["flag_text"] and l["injury"] == "unknown"


def test_manual_leg_after_kickoff_has_no_p_and_no_price_but_keeps_the_market():
    g = cb.find_game(GAMES, "HOU", date(2026, 12, 6))
    inj = [Injury(name="Ezra Hale", slug="ezra-hale-109", team="HOU", status="Questionable", reserve=False, note="knee")]
    late = datetime(2026, 12, 7, 2, tzinfo=timezone.utc)
    l = cb.manual_leg(HALE, g, date(2026, 12, 6), GRIDS, inj, "nfl-hou-pit-2026-12-06", HALE_MARKET, "REC YDS", 10, late)
    assert l["p_adj"] is None and l["ask"] is None and "game started" in l["flag_text"]
    assert l["market_slug"] == HALE_MARKET["slug"] and l["injury"] == "Questionable"  # still settles from Polymarket


def test_pick_player_needs_one_match():
    two = [HALE, StatzPlayer(name="Ezra Hale", slug="ezra-hale-200", team="BUF")]
    assert cb.pick_player([HALE, StatzPlayer(name="Ezra Halewood", slug="x", team="NE")], "Ezra Hale", None) == HALE
    assert cb.pick_player(two, "Ezra Hale", "ezra-hale-200").team == "BUF"
    with pytest.raises(cb.ManualLegError, match="matches 2 players"):
        cb.pick_player(two, "Ezra Hale", None)
    with pytest.raises(cb.ManualLegError, match="no player"):
        cb.pick_player([], "Nobody", None)


def test_resolve_manual_leg_end_to_end(monkeypatch):
    from tests.conftest import FakeStatz
    import nfl_spi.sources.polymarket_us as pm
    import nfl_spi.sources.statz_nfl as sz

    class S(FakeStatz):
        async def search(self, names):
            return {n: [HALE] for n in names}

    monkeypatch.setattr(sz, "Statz", S)
    seen = []
    monkeypatch.setattr(pm, "fetch_event", lambda slug: seen.append(slug) or HOU_PIT_EVENT)
    l = cb.resolve_manual_leg("ezra hale", "REC YDS", 10, date(2026, 12, 6), now=NOW)
    assert seen == ["nfl-hou-pit-2026-12-06"] and l["market_slug"] == HALE_MARKET["slug"] and l["p_adj"] is not None
    with pytest.raises(cb.ManualLegError, match="no game on 2026-12-13"):
        cb.resolve_manual_leg("ezra hale", "REC YDS", 10, date(2026, 12, 13), now=NOW)
    with pytest.raises(cb.ManualLegError, match="stat must be"):
        cb.resolve_manual_leg("ezra hale", "PTS", 10, date(2026, 12, 6))
    json.dumps(l)  # plain JSON for the API


def test_old_leg_rows_load_with_empty_defense_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "COMBOS_DIR", tmp_path)
    old = [c for c in cb.LEG_COLS if not c.startswith("opp_def")]
    pd.DataFrame([{c: "" for c in old} | {"combo_id": "a1", "leg_no": "1"}]).to_csv(cb.legs_path(), index=False)
    legs = cb.load()[1]
    assert legs.opp_def_stat.tolist() == [""] and pd.isna(legs.opp_def_rank.iloc[0])
