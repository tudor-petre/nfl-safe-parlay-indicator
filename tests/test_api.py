"""The JSON API, offline: Polymarket and Statz answered from fixtures (tests/conftest.py)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api
import nfl_spi.board as bd
import nfl_spi.combos as combos_mod
from tests.conftest import BEFORE, HOU_PIT


@pytest.fixture
def client(fake_sources, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "build_board", lambda week: bd.build_board(week, background=False, now=BEFORE))
    monkeypatch.setattr(api, "_now", lambda: BEFORE)
    monkeypatch.setattr(api.picks_mod, "PICKS_PATH", tmp_path / "picks.csv")
    monkeypatch.setattr(api.combos_mod, "COMBOS_DIR", tmp_path)
    api._boards.clear()
    return TestClient(api.app)


def new(client):
    r = client.post("/api/boards", json={})
    assert r.status_code == 200
    return r.json()


def legs(client, board, **params):
    r = client.get(f"/api/boards/{board['id']}/legs", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_summary_lists_the_weeks_games_with_load_status(client):
    s = new(client)
    assert (s["week"], s["done"], s["sources"], s["matched"]) == (13, True, {"Polymarket": None, "Statz": None}, 12)
    games = {(g["away"]["abbr"], g["home"]["abbr"]): g for g in s["games"]}
    assert games[("HOU", "PIT")]["status"] == "loaded" and games[("HOU", "PIT")]["props"] == 12
    assert games[("WSH", "TEN")]["status"] == "loaded" and games[("WSH", "TEN")]["slug"] == "nfl-was-ten-2026-12-06"
    assert games[("KC", "LAR")]["status"] == "final"
    assert "grid PIT rushing_yards" in s["statz_errors"]


def test_legs_pass_the_defaults_priced_at_the_event_ask(client, fake_sources):
    out = legs(client, new(client))
    got = [(l["player"], l["stat"], l["line"]) for l in out["legs"]]
    assert got[0] == ("Rowan Pike", "PASS TD", 1)  # leads at its 0.73 event ask
    assert set(got[1:]) == {("Ezra Hale", "REC YDS", 4), ("Rowan Pike", "PASS YDS", 125)}
    edges = [l["edge_adj"] for l in out["legs"]]
    assert edges == sorted(edges, reverse=True)
    for l in out["legs"]:  # edge = p - (best ask + fee), no stake
        assert l["cost"] == pytest.approx(l["ask"] + 0.11 * l["ask"] * (1 - l["ask"]))
        assert l["edge_adj"] == pytest.approx(l["p_adj"] - l["cost"])
        assert "price_source" not in l and "fill_price" not in l
    assert fake_sources == [] and "pricing" not in out and out["loading"] is False  # no order book read


def test_every_leg_carries_its_injury_status_whatever_the_filter(client):
    b = new(client)
    for params in ({}, {"hide": "injury"}):
        assert all(l["injury"] == "Healthy" for l in legs(client, b, **params)["legs"])


def test_featured_is_the_top_positive_edge_leg(client):
    out = legs(client, new(client))
    f = out["featured"]
    assert f["edge_adj"] > 0 and f["injury"] != "Out"
    assert f["market_slug"] == out["legs"][0]["market_slug"]


def test_pill_day_and_game_selection(client):
    b = new(client)
    assert [l["stat"] for l in legs(client, b, group="REC")["legs"]] == ["REC YDS"]
    assert {l["stat"] for l in legs(client, b, group="PASS")["legs"]} == {"PASS YDS", "PASS TD"}
    assert len(legs(client, b, date="2026-12-07")["legs"]) == 0 and len(legs(client, b, date="2026-12-06")["legs"]) == 3
    assert len(legs(client, b, game=HOU_PIT)["legs"]) == 3 and legs(client, b, game="nfl-gb-no-2026-12-06")["legs"] == []


@pytest.mark.parametrize("params", [{"group": "XYZ"}, {"stats": "FOO"}, {"hide": "minutes"}, {"tier": "nope"},
                                    {"rank_by": "ask"}, {"date": "Sunday"}])
def test_bad_params_are_rejected(client, params):
    b = new(client)
    assert client.get(f"/api/boards/{b['id']}/legs", params=params).status_code == 422


def test_opened_leg_shows_its_order_depth_even_if_filtered_out(client, fake_sources):
    b = new(client)
    scored = bd.build_board(background=False, now=BEFORE).score()
    slug = scored[(scored.stat == "REC") & (scored.line == 1)].market_slug.iloc[0]  # ask 0.99: fails max price
    d = client.get(f"/api/boards/{b['id']}/legs/{slug}").json()
    assert fake_sources == [slug] and d["leg"]["ask"] == pytest.approx(0.99)  # priced at the ask, book for depth
    assert d["depth"]["asks"][0] == [0.82, 25.0] and d["depth_error"] is None
    assert len(d["games"]) == d["leg"]["games"] == 11 and all(g["hit"] for g in d["games"])
    assert "or more" in d["rules_text"]


def test_a_new_refresh_stops_the_old_boards_loading(client):
    first = new(client)
    new(client)
    assert api._boards[first["id"]]._stopped


def test_old_single_picks_settle_by_hand_and_show_as_history(client):
    import pandas as pd

    from nfl_spi import picks as pk
    pk.save_picks(pd.DataFrame([{"market_slug": "m1", "player": "Ezra Hale", "stat": "REC YDS", "line": 4,
                                 "cost": 0.85, "p_adj": 0.9, "p_raw": 1.0, "status": "pending",
                                 "logged_at": "2026-12-05T12:00:00+00:00", "kickoff": "2026-12-07T01:20:00+00:00"}]),
                  api.picks_mod.PICKS_PATH)
    assert client.post("/api/picks/m1/settle", json={"result": "push"}).status_code == 422
    assert client.post("/api/picks/m1/settle", json={"result": "void", "price": 2}).status_code == 422
    assert client.post("/api/picks/nope/settle", json={"result": "hit"}).status_code == 404
    assert client.post("/api/picks/m1/settle", json={"result": "hit"}).json() == {"ok": True}
    r = client.get("/api/results").json()
    assert r["summary"] is None and r["combos"] == []  # no combos yet
    assert (r["single"]["summary"]["hits"], r["single"]["picks"][0]["settled_by"]) == (1, "manual")
    assert [row["bucket"] for row in r["calibration"]["p_adj"]] == ["<80", "80–85", "85–90", "90–95", "95–100"]
    assert r["calibration"]["p_adj"][3]["picks"] == 1
    assert client.get("/api/results?source=combo").json()["calibration"]["p_adj"][3]["picks"] == 0
    assert client.get("/api/results?source=bogus").status_code == 422


def test_settle_endpoint_with_nothing_due(client):
    assert client.post("/api/settle").json() == {"settled": 0, "errors": {}}


def test_unknown_board_and_leg(client):
    assert client.get("/api/boards/nope").status_code == 404
    b = new(client)
    assert client.get(f"/api/boards/{b['id']}/legs/no-such-market").status_code == 404


# --- combos ---


def test_check_endpoint(client):
    l1 = {"p_adj": 0.9, "player": "A", "team": "HOU", "opponent": "PIT", "date": "2026-12-06"}
    l2 = {"p_adj": 0.8, "player": "B", "team": "PIT", "opponent": "HOU", "kickoff": "2026-12-07T01:20:00+00:00"}
    out = client.post("/api/check", json={"legs": [l1, l2], "multiplier": 1.5}).json()
    assert out["p_all"] == pytest.approx(0.72) and out["ev_per_dollar"] == pytest.approx(0.08)
    assert out["same_game"] == ["2026-12-06:HOU-PIT"] and out["rough"]  # Sunday night game, either side
    assert client.post("/api/check", json={"legs": [l1]}).status_code == 422


def test_log_a_combo_of_board_legs_from_the_server_side_rows(client, fake_sources):
    b = new(client)
    shown = legs(client, b)["legs"]
    refs = [{"board_id": b["id"], "slug": l["market_slug"]} for l in shown[:2]]
    r = client.post("/api/combos", json={"legs": refs, "cost": 10, "multiplier": 2.1, "note": "sun"})
    assert r.status_code == 200 and "2-leg combo" in r.json()["message"]
    assert fake_sources == []  # logging reads no order book
    res = client.get("/api/results").json()
    c = res["combos"][0]
    assert (c["status"], c["cost"], c["multiplier"], c["note"], c["waiting_on"]) == ("pending", 10, 2.1, "sun", "2026-12-06")
    assert [l["p_adj"] for l in c["legs"]] == pytest.approx([l["p_adj"] for l in shown[:2]])  # frozen as scored
    assert [l["ask"] for l in c["legs"]] == pytest.approx([l["ask"] for l in shown[:2]])
    names = [l["player"] for l in shown[:2]]
    assert c["same_game"] == ["2026-12-06:HOU-PIT"] and c["same_player"] == ([names[0]] if len(set(names)) == 1 else [])
    assert res["summary"]["pending"] == 1
    logged = pd.read_csv(combos_mod.legs_path(), dtype=str, keep_default_na=False)
    assert logged.opp_def_stat.tolist() == [l["def_stat"] or "" for l in shown[:2]]  # written at pick time
    assert logged.opp_def_rank.tolist() == [str(int(l["def_rank"])) if l["def_rank"] else "" for l in shown[:2]]

    cid = c["combo_id"]
    assert client.patch(f"/api/combos/{cid}", json={"multiplier": 0.5}).status_code == 422
    assert client.patch(f"/api/combos/{cid}", json={"cost": 12}).json() == {"ok": True}
    assert client.delete(f"/api/combos/{cid}/legs/1").status_code == 422  # would leave one leg
    assert client.put(f"/api/combos/{cid}/legs/1/lfmp", json={"lfmp": 0.5}).status_code == 422  # not a void
    assert client.post(f"/api/combos/{cid}/legs/1/settle", json={"result": "push"}).status_code == 422
    assert client.post(f"/api/combos/{cid}/legs/1/settle", json={"result": "miss"}).json() == {"ok": True}
    assert client.get("/api/results").json()["combos"][0]["status"] == "lost"
    assert client.delete("/api/combos/nope").status_code == 404
    assert client.delete(f"/api/combos/{cid}").json() == {"ok": True}
    assert client.get("/api/results").json()["combos"] == []


def test_combo_refused_for_an_expired_board_or_a_bad_leg(client):
    refs = [{"board_id": "gone", "slug": "x"}, {"board_id": "gone", "slug": "y"}]
    assert client.post("/api/combos", json={"legs": refs, "cost": 10, "multiplier": 2}).status_code == 404
    assert client.post("/api/combos", json={"legs": [{}, {}], "cost": 10, "multiplier": 2}).status_code == 422


def test_manual_leg_errors_are_shown_to_the_user(client, monkeypatch):
    def boom(*a, **kw):
        raise api.combos_mod.ManualLegError("'Nobody' matches 2 players: ...; pick one")
    monkeypatch.setattr(api.combos_mod, "resolve_manual_leg", boom)
    r = client.post("/api/manual-leg", json={"player": "Nobody", "stat": "REC", "line": 3, "date": "2026-12-06"})
    assert r.status_code == 422 and "pick one" in r.json()["detail"]


def test_weather_flag_and_hide_toggle(client, monkeypatch):
    windy = {"roof": "open", "wind": 21.0, "precip": 0.0, "snow": 0.0, "temp": 35.0, "error": None}
    monkeypatch.setattr(bd, "game_weather", lambda eg: {s: windy for s in eg})
    b = new(client)
    shown = legs(client, b)["legs"]
    assert shown and all(x["flag_weather"] is True and x["weather_wind"] == 21.0 for x in shown)
    assert all("weather" in x["flag_text"] for x in shown)
    assert legs(client, b, hide="weather")["passing"] == 0  # every qualifying leg here is passing / catching
