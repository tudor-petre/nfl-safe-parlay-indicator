"""Statz NFL source. Fixtures are synthetic (scripts/synth_statz.py): real JSON shape, invented names and numbers."""

import asyncio
import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from nfl_spi.sources import statz_nfl as sz

FX = Path(__file__).parent / "fixtures" / "statz"


def raw(name):
    return json.loads((FX / f"{name}.json").read_text())


def sc(name):
    return raw(name)["structuredContent"]


# --- parsers ---


def test_team_grid_columns_rows_and_usage():
    g = sz.parse_team_grid(sc("grid_hou_passing_yards"), "HOU", "passing_yards")
    assert len(g.games) == 15 and g.last_game_key == "1029"
    assert (g.games[0].date, g.games[0].label, g.games[0].opponent, g.games[0].home) == (date(2026, 11, 29), "W12", "BAL", True)
    assert g.games[-1].label == "W17 '25"  # the window crosses into last season
    qb = g.rows["rowan-pike-102"]
    assert qb.values[:3] == [345, 233, 206] and qb.usage[:3] == [56, 39, 23]  # sub-value = pass attempts


def test_zero_is_played_and_null_is_not():
    rush = sz.parse_team_grid(sc("grid_hou_rushing_yards"), "HOU", "rushing_yards").rows
    wr = next(r for r in rush.values() if r.name == "Ezra Hale")
    assert wr.values[0] == 0 and wr.usage[0] == 0  # a WR with no carries: 0, not blank
    assert wr.values[8] is None and wr.usage[8] is None  # a game he didn't play


def test_player_without_any_figure_has_no_row():
    rec = sz.parse_team_grid(sc("grid_hou_receiving_yards"), "HOU", "receiving_yards")
    assert "rowan-pike-102" not in rec.rows  # the QB never caught a pass in the window


def test_count_grid_has_no_usage():
    car = sz.parse_team_grid(sc("grid_hou_carries"), "HOU", "carries")
    assert all(u is None for r in car.rows.values() for u in r.usage)


def test_injuries_game_week_and_reserve_lists():
    inj = sz.parse_injuries(sc("injuries_hou"), "HOU")
    assert len(inj) == 24 and sum(i.reserve for i in inj) == 12
    assert {i.status for i in inj} == {"Out", "Questionable", "Injured reserve", "Reserve/PUP"}
    assert all(i.team == "HOU" and i.note == "Synthetic injury note." for i in inj)


def test_games_week_kickoff_and_win_probability():
    gs = sz.parse_games(sc("games_upcoming"))
    assert len(gs) == 14 and {g.week for g in gs} == {13}
    final = [g for g in gs if g.final]
    assert len(final) == 1 and final[0].kickoff is None
    hou = next(g for g in gs if g.away.abbr == "HOU")
    assert (hou.away.name, hou.home.name) == ("Houston Texans", "Pittsburgh Steelers")
    assert (hou.game_id, hou.home.abbr, hou.kickoff) == (1047, "PIT", datetime(2026, 12, 7, 1, 20, tzinfo=timezone.utc))
    assert (hou.away.win_probability, hou.home.win_probability) == (47.1, 52.9)


def test_projections_in_our_stat_labels_including_comp_att():
    p = {x.name: x for x in sz.parse_projections(sc("projections_hou"), "HOU")}
    qb = p["Rowan Pike"].values
    assert (qb["PASS YDS"], qb["COMP"], qb["ATT"], qb["INT"]) == (299.8, 18.0, 39.1, 0.7)
    assert "REC" not in qb  # no receiving projection for the QB
    wr = p["Ezra Hale"].values
    assert wr["SCRIM YDS"] == round(wr["RUSH YDS"] + wr["REC YDS"], 1) == 74.1
    assert len(p) == 11  # the team defense row (no slug) is left out


def test_projections_only_for_their_own_week_and_teams_with_a_game():
    assert len(sz.parse_projections(sc("projections_hou"), "HOU", week=13)) == 11
    assert sz.parse_projections(sc("projections_hou"), "HOU", week=14) == []  # Statz projects week 13 only
    assert sz.parse_projections({"subtitle": "NFL · Week 13, 2026", "panels": []}, "BAL", week=13) == []  # on a bye


def test_search():
    assert [(p.name, p.slug, p.team) for p in sz.parse_search(sc("search_player"))][0] == ("Rowan Pike", "rowan-pike-102", "HOU")


# --- session: per-item errors and the grid cache ---


class FakeSession:
    """Answers get_team_game_by_game from the HOU fixtures; any other team is a Statz error.
    `new_game` adds a newer column key, as if the team had played since."""

    def __init__(self, new_game=False):
        self.calls, self.new_game = [], new_game

    async def call_tool(self, tool, args):
        self.calls.append((tool, args))
        if args.get("team") != "HOU":
            r = raw("grid_unknown_team")
        else:
            r = copy.deepcopy(raw(f"grid_hou_{args['stat']}"))
            if self.new_game:
                r["structuredContent"]["panels"][0]["columns"][0]["key"] = "2000"
        return SimpleNamespace(is_error=r["isError"], structured_content=r["structuredContent"],
                               content=[SimpleNamespace(**c) for c in r["content"]])


def grids(session, needs, cache):
    s = sz.Statz()
    s._session = session
    return asyncio.run(s.team_grids(needs, cache))


NEEDS = {"HOU": ["receiving_yards", "rushing_yards", "passing_yards"]}


def test_grid_cache_reuses_until_the_team_plays_again(tmp_path):
    cache = sz.GridCache(tmp_path)
    first = FakeSession()
    out = grids(first, NEEDS, cache)
    assert len(first.calls) == 3 and len(list(tmp_path.iterdir())) == 3
    assert all(not isinstance(g, str) for g in out.values())

    again = FakeSession()  # same last game: only the probe grid is fetched
    out2 = grids(again, NEEDS, cache)
    assert [a["stat"] for _, a in again.calls] == ["passing_yards"]
    assert out2 == out

    played = FakeSession(new_game=True)  # newer game: every grid is fetched again
    grids(played, NEEDS, cache)
    assert len(played.calls) == 3


def test_team_errors_are_returned_per_item(tmp_path):
    out = grids(FakeSession(), {**NEEDS, "XXX": ["receptions", "carries"]}, sz.GridCache(tmp_path))
    assert isinstance(out[("XXX", "receptions")], str) and "No NFL team matches" in out[("XXX", "carries")]
    assert out[("HOU", "receiving_yards")].team == "HOU"
