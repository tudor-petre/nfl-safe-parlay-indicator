"""Offline fakes for the board and API tests: Polymarket and Statz answered from fixtures."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import nfl_spi.board as bd
from nfl_spi.sources.polymarket_us import parse_book, parse_event
from nfl_spi.sources.statz_nfl import parse_def_ranks, parse_games, parse_injuries, parse_projections, parse_team_grid
from nfl_spi.stadiums import STADIUMS

FX = Path(__file__).parent / "fixtures"
BEFORE = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)  # Sunday morning, before every week-13 kickoff left
EVENT = json.loads((FX / "polymarket/event_nfl-hou-pit-2026-12-06_trimmed.json").read_text())["event"]
LEAGUE = json.loads((FX / "polymarket/league_nfl_events.json").read_text())
HOU_PIT = "nfl-hou-pit-2026-12-06"

# The Polymarket fixture's real players -> synthetic Statz players on the same team (by stat).
NAMES = {"HOU": {"COMP": "Rowan Pike", "ATT": "Rowan Pike", "PASS YDS": "Rowan Pike", "PASS TD": "Rowan Pike",
                 "CAR": "Abel Thorne", "RUSH YDS": "Abel Thorne", "REC": "Ezra Hale", "REC YDS": "Ezra Hale"},
         "PIT": {}}
PIT_PLAYER = "Vito Jarrow"
LINES = {"REC YDS": 4}  # Ezra Hale REC YDS 4+: 11 straight games, 9 this season -> qualifies at 0.82


def sc(name):
    return json.loads((FX / f"statz/{name}.json").read_text())["structuredContent"]


def synthetic_props(now=BEFORE):
    props, skipped = parse_event(EVENT, now)
    out = []
    for p in props:
        name = NAMES[p.team].get(p.stat, PIT_PLAYER if p.team == "PIT" else None)
        out.append(p.model_copy(update={"player_name": name, "line": LINES.get(p.stat, p.line)}))
    return out, skipped


class FakeStatz:
    """Statz answered from the synthetic fixtures; anything without a fixture is a per-item error."""

    fail_games = False

    def __init__(self, *a, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def games(self, week=None):
        if FakeStatz.fail_games:
            raise ConnectionError("statz down")
        return parse_games(sc("games_upcoming"))

    async def injuries(self, teams):
        return {t: parse_injuries(sc(f"injuries_{t.lower()}"), t) if (FX / f"statz/injuries_{t.lower()}.json").exists()
                else [] for t in teams}

    async def projections(self, teams, week=None):
        return {t: parse_projections(sc("projections_hou"), t) if t == "HOU" else [] for t in teams}

    async def team_grids(self, needs, cache):
        out = {}
        for team, stats in needs.items():
            for s in stats:
                name = f"grid_{team.lower()}_{s}"
                out[(team, s)] = (parse_team_grid(sc(name), team, s) if (FX / f"statz/{name}.json").exists()
                                  else f"StatzError: no fixture {name}")
        return out

    async def def_ranks(self, season):
        d = sc("def_ranks")
        return parse_def_ranks(d["leaders"], d["standings"], 2026, STADIUMS)  # PIT: #1 pass D, 12 games

    async def search(self, names):
        return {n: [] for n in names}


BOOK = parse_book(json.loads((FX / "polymarket/book_recyd.json").read_text()))  # asks from 0.82 (25 contracts)


@pytest.fixture
def fake_sources(monkeypatch):
    """Board loading and order books served from fixtures. Returns the list of slugs whose book was read."""
    books_read: list[str] = []
    hou_pit = {"slug": HOU_PIT, "startTime": EVENT["startTime"], "teams": EVENT["teams"]}
    monkeypatch.setattr(bd, "Statz", FakeStatz)
    monkeypatch.setattr(FakeStatz, "fail_games", False)
    monkeypatch.setattr(bd, "list_events", lambda client: LEAGUE["events"] + [hou_pit])
    monkeypatch.setattr(bd, "fetch_props", lambda slugs, client=None, now=None:
                        synthetic_props(now) if slugs == [HOU_PIT] else ([], []))

    def fetch_book(slug):
        books_read.append(slug)
        return BOOK

    monkeypatch.setattr(bd, "fetch_book", fetch_book)
    monkeypatch.setattr(bd, "game_weather", lambda event_games: {  # calm everywhere; no network
        s: {"roof": "open", "wind": 5.0, "precip": 0.0, "snow": 0.0, "temp": 50.0, "error": None} for s in event_games})
    return books_read
