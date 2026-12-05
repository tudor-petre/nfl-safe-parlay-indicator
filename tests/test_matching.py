import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from nfl_spi.matching import match_props, needs_search, normalize, resolve, rosters_from_grids
from nfl_spi.models import Prop, StatzPlayer
from nfl_spi.sources.statz_nfl import parse_team_grid

FX = Path(__file__).parent / "fixtures" / "statz"


def grid(name, team, stat):
    return parse_team_grid(json.loads((FX / f"{name}.json").read_text())["structuredContent"], team, stat)


GRIDS = [grid(f"grid_hou_{s}", "HOU", s) for s in ("passing_yards", "rushing_yards", "receiving_yards")]
GRIDS.append(grid("grid_pit_receiving_yards", "PIT", "receiving_yards"))
ROSTERS, HIDDEN = rosters_from_grids(GRIDS)


def prop(name, team="HOU", opponent="PIT"):
    return Prop(player_name=name, team=team, opponent=opponent, game_id="nfl-hou-pit-2026-12-06",
                kickoff=datetime(2026, 12, 7, 1, 20, tzinfo=timezone.utc), stat="REC", line=3,
                yes_best_ask=0.8, yes_best_bid=0.78, spread=0.02, market_slug="m", market_url="u",
                rules_text="", dnp_rule="LFMP")


def test_roster_is_the_union_of_a_teams_grids():
    hou = {p.name for p in ROSTERS["HOU"]}
    assert "Rowan Pike" in hou  # only on the passing and rushing grids
    assert "Ezra Hale" in hou  # on the rushing and receiving grids, listed once
    assert len(hou) == len({p.slug for p in ROSTERS["HOU"]})
    assert HIDDEN["HOU"] == max(g.hidden for g in GRIDS if g.team == "HOU")


@pytest.mark.parametrize("raw, key", [
    ("C.J. Stroud", "cj stroud"), ("CJ Stroud", "cj stroud"), ("D.K. Metcalf", "dk metcalf"),
    ("Marvin Harrison Jr.", "marvin harrison"), ("Kenneth Walker III", "kenneth walker"),
    ("Ja'Marr Chase", "jamarr chase"), ("Amon-Ra St. Brown", "amon ra st brown"),
])
def test_normalize(raw, key):
    assert normalize(raw) == key


def test_exact_and_suffix_match_on_the_props_team():
    matched, unmatched = match_props([prop("Rowan Pike"), prop("Theo Barnett Jr.")], ROSTERS)
    assert unmatched == []
    assert [(m.player.name, m.method, m.team_mismatch) for m in matched] == [
        ("Rowan Pike", "exact", False), ("Theo Barnett", "exact", False)]


def test_initials_and_first_name_prefix():
    rosters = {"HOU": [StatzPlayer(name="C.J. Doe", slug="cj-doe-1", team="HOU"),
                       StatzPlayer(name="Joshua Calloway", slug="joshua-calloway-2", team="HOU")]}
    assert resolve("CJ Doe", "HOU", rosters)[0].slug == "cj-doe-1"
    assert resolve("Josh Calloway", "HOU", rosters) == (rosters["HOU"][1], "first-name prefix")


def test_ambiguous_names_are_not_guessed():
    rosters = {"HOU": [StatzPlayer(name="Sam Lee", slug="a", team="HOU"), StatzPlayer(name="Sam Lee", slug="b", team="HOU")]}
    player, reason = resolve("Sam Lee", "HOU", rosters)
    assert player is None and reason.startswith("ambiguous on HOU")


def test_player_on_the_other_teams_roster_is_a_team_mismatch():
    matched, _ = match_props([prop("Rowan Pike", team="PIT", opponent="HOU")], ROSTERS)
    m = matched[0]
    assert (m.method, m.player.team, m.team_mismatch) == ("other team", "HOU", True)


def test_search_fallback_and_needs_search():
    props = [prop("Rowan Pike"), prop("Newly Signed")]
    assert needs_search(props, ROSTERS) == ["Newly Signed"]
    found = StatzPlayer(name="Newly Signed", slug="newly-signed-9", team="HOU")
    matched, unmatched = match_props(props, ROSTERS, {"Newly Signed": [found]})
    assert unmatched == [] and (matched[1].method, matched[1].team_mismatch) == ("search", False)


def test_unmatched_reason_mentions_players_statz_hides():
    _, unmatched = match_props([prop("Nobody Here")], ROSTERS, {"Nobody Here": []}, {"HOU": 4})
    reason = unmatched[0].reason
    assert "no Statz player named 'Nobody Here' on the HOU roster or Statz search" in reason
    assert "Statz hides 4 HOU player(s) with fewer than 5 games" in reason
    _, plain = match_props([prop("Nobody Here")], ROSTERS, hidden={"HOU": 0})
    assert "hides" not in plain[0].reason
