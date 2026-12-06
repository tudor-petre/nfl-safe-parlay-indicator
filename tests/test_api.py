"""The JSON API, offline: Polymarket and Statz answered from fixtures (tests/conftest.py)."""

import pytest
from fastapi.testclient import TestClient

import api
import nfl_spi.board as bd
from tests.conftest import BEFORE, HOU_PIT


@pytest.fixture
def client(fake_sources, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "build_board", lambda week: bd.build_board(week, background=False, now=BEFORE))
    monkeypatch.setattr(api, "_now", lambda: BEFORE)
    monkeypatch.setattr(api.picks_mod, "PICKS_PATH", tmp_path / "picks.csv")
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


def test_legs_pass_the_defaults_and_get_book_prices(client, fake_sources):
    out = legs(client, new(client))
    got = [(l["player"], l["stat"], l["line"]) for l in out["legs"]]
    # every book fills at 0.82, so REC YDS (p_adj .905) leads; PASS YDS and PASS TD tie at p_adj .880
    assert got[0] == ("Ezra Hale", "REC YDS", 4)
    assert set(got[1:]) == {("Rowan Pike", "PASS YDS", 125), ("Rowan Pike", "PASS TD", 1)}
    edges = [l["edge_adj"] for l in out["legs"]]
    assert edges == sorted(edges, reverse=True)
    assert {l["price_source"] for l in out["legs"]} == {"book"}  # every filtered leg's book was read
    assert sorted(fake_sources) == sorted(l["market_slug"] for l in out["legs"])  # and only those books
    assert out["pricing"] == {"done": 3, "total": 3, "pending": 0} and out["loading"] is False


def test_every_leg_carries_its_injury_status_whatever_the_filter(client):
    b = new(client)
    for params in ({}, {"hide": "injury"}):
        assert all(l["injury"] == "Healthy" for l in legs(client, b, **params)["legs"])


def test_featured_is_a_book_confirmed_positive_edge_leg(client):
    out = legs(client, new(client))
    f = out["featured"]
    assert f["price_source"] == "book" and f["edge_adj"] > 0 and f["injury"] != "Out"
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


def test_opened_leg_is_priced_from_its_book_even_if_filtered_out(client, fake_sources):
    b = new(client)
    scored = bd.build_board(background=False, now=BEFORE).score()
    slug = scored[(scored.stat == "REC") & (scored.line == 1)].market_slug.iloc[0]  # ask 0.99: fails max price
    d = client.get(f"/api/boards/{b['id']}/legs/{slug}").json()
    assert slug in fake_sources and d["leg"]["price_source"] == "book"
    assert d["depth"]["asks"][0] == [0.82, 25.0] and d["depth_error"] is None
    assert len(d["games"]) == d["leg"]["games"] == 11 and all(g["hit"] for g in d["games"])
    assert "or more" in d["rules_text"]


def test_a_new_refresh_stops_the_old_boards_pricing(client):
    first = new(client)
    new(client)
    assert api._boards[first["id"]]._stopped


def test_log_pick_then_results(client):
    b = new(client)
    leg = legs(client, b)["legs"][0]
    url = f"/api/boards/{b['id']}/legs/{leg['market_slug']}/pick"
    first = client.post(url).json()
    assert first["logged"] and "book price" in first["message"]
    assert client.post(url).json() == {"logged": False, "message": "Already in the pick log"}
    r = client.get("/api/results").json()
    assert (r["summary"]["pending"], r["summary"]["hits"]) == (1, 0)
    p = r["picks"][0]
    assert (p["market_slug"], p["price_source"], p["status"]) == (leg["market_slug"], "book", "pending")
    assert p["cost"] == pytest.approx(leg["cost"])  # the price the leg showed, fee included


def test_settle_by_hand_and_results(client):
    b = new(client)
    slug = legs(client, b)["legs"][0]["market_slug"]
    client.post(f"/api/boards/{b['id']}/legs/{slug}/pick")
    assert client.post(f"/api/picks/{slug}/settle", json={"result": "push"}).status_code == 422
    assert client.post(f"/api/picks/{slug}/settle", json={"result": "void", "price": 2}).status_code == 422
    assert client.post("/api/picks/nope/settle", json={"result": "hit"}).status_code == 404
    assert client.post(f"/api/picks/{slug}/settle", json={"result": "hit"}).json() == {"ok": True}
    r = client.get("/api/results").json()
    assert (r["summary"]["hits"], r["picks"][0]["settled_by"]) == (1, "manual")
    assert [row["bucket"] for row in r["calibration"]["p_adj"]] == ["<80", "80–85", "85–90", "90–95", "95–100"]


def test_settle_endpoint_with_nothing_due(client):
    assert client.post("/api/settle").json() == {"settled": 0, "errors": {}}


def test_no_logging_after_kickoff(client, monkeypatch):
    from datetime import datetime, timezone
    b = new(client)
    slug = legs(client, b)["legs"][0]["market_slug"]
    monkeypatch.setattr(api, "_now", lambda: datetime(2026, 12, 7, 2, tzinfo=timezone.utc))
    assert client.post(f"/api/boards/{b['id']}/legs/{slug}/pick").status_code == 409


def test_unknown_board_and_leg(client):
    assert client.get("/api/boards/nope").status_code == 404
    b = new(client)
    assert client.get(f"/api/boards/{b['id']}/legs/no-such-market").status_code == 404
