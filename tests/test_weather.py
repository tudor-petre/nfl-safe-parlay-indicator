"""Weather flag: the rule, the kickoff hour, the Open-Meteo call (mocked) and the stadium table."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from nfl_spi.filters import weather_flag
from nfl_spi.sources.open_meteo import at_kickoff, game_weather
from nfl_spi.stadiums import STADIUMS

KICK = datetime(2026, 12, 6, 21, 25, tzinfo=timezone.utc)  # 4:25 pm ET
OPEN = {"roof": "open", "wind": 5.0, "precip": 0.0, "snow": 0.0, "temp": 40.0, "error": None}


@pytest.mark.parametrize("stat, w, expected", [
    ("RUSH YDS", {**OPEN, "wind": 30.0}, False),   # rushing never
    ("CAR", None, False),
    ("PASS YDS", {**OPEN, "roof": "dome"}, False),
    ("PASS YDS", {**OPEN, "roof": "retractable", "wind": 30.0}, None),
    ("REC", {**OPEN, "wind": 15.0}, True),
    ("REC", {**OPEN, "wind": 14.9}, False),
    ("COMP", {**OPEN, "precip": 0.1}, True),
    ("ATT", {**OPEN, "precip": 0.09}, False),
    ("PASS TD", {**OPEN, "snow": 0.01}, True),
    ("REC YDS", {"roof": "open", "error": "Open-Meteo: ConnectError: down"}, None),
    ("REC YDS", None, None),
])
def test_weather_flag(stat, w, expected):
    assert weather_flag(stat, w) is expected


def hourly(hours=("2026-12-06T20:00", "2026-12-06T21:00"), wind=(3.0, 18.0)):
    n = len(hours)
    return {"time": list(hours), "wind_speed_10m": list(wind), "precipitation": [0.0] * n,
            "snowfall": [0.0] * n, "temperature_2m": [33.0] * n}


def test_at_kickoff_reads_the_hour_that_contains_kickoff():
    assert at_kickoff(hourly(), KICK) == {"wind": 18.0, "precip": 0.0, "snow": 0.0, "temp": 33.0}
    assert at_kickoff(hourly(hours=("2026-12-06T20:00", "2026-12-06T22:00")), KICK) is None


GAMES = {"g-pit": ("HOU", "PIT", KICK), "g-hou": ("PIT", "HOU", KICK), "g-det": ("GB", "DET", KICK)}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_game_weather_several_locations_and_no_call_for_domes():
    calls = []

    def handler(req):
        calls.append(req)
        assert req.url.params["latitude"].count(",") == 1  # PIT and HOU; DET is a dome
        return httpx.Response(200, json=[{"hourly": hourly()}, {"hourly": hourly(wind=(1.0, 2.0))}])

    w = game_weather(GAMES, client(handler))
    assert len(calls) == 1
    assert w["g-pit"]["wind"] == 18.0 and w["g-pit"]["roof"] == "open"
    assert w["g-hou"]["wind"] == 2.0 and w["g-hou"]["roof"] == "retractable"
    assert w["g-det"] == {"roof": "dome", "error": None}


def test_game_weather_single_location_is_a_bare_object():
    w = game_weather({"g-pit": GAMES["g-pit"]}, client(lambda req: httpx.Response(200, json={"hourly": hourly()})))
    assert w["g-pit"]["wind"] == 18.0


def test_game_weather_down_marks_every_outdoor_game_and_never_raises():
    def handler(req):
        raise httpx.ConnectError("down")

    w = game_weather(GAMES, client(handler))
    assert w["g-pit"]["error"].startswith("Open-Meteo: ConnectError") and w["g-hou"]["error"]
    assert w["g-det"]["error"] is None
    assert weather_flag("PASS YDS", w["g-pit"]) is None


def test_stadiums_cover_every_team():
    teams = set(re.findall(r"\b([A-Z]{2,3}): \[", (Path(__file__).parents[1] / "web/src/teams.ts").read_text()))
    assert set(STADIUMS) == teams and len(teams) == 32
    for lat, lon, roof in STADIUMS.values():
        assert 24 < lat < 49 and -125 < lon < -70 and roof in ("dome", "retractable", "open")
