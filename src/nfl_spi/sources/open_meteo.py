"""Kickoff-hour forecast for each game's home stadium, from Open-Meteo (free, no key).

One call per refresh for every non-dome stadium (several locations in one request). Never raises: a
failure puts an error on each game, which the board shows as weather? (docs/DATA_SOURCES.md, Open-Meteo).
"""

from datetime import datetime, timezone

import httpx

from nfl_spi import config
from nfl_spi.stadiums import STADIUMS

HOURLY = "temperature_2m,precipitation,snowfall,wind_speed_10m"


def at_kickoff(hourly: dict, kickoff: datetime) -> dict | None:
    """The forecast for the UTC hour that contains kickoff, or None if the response doesn't cover it."""
    hour = kickoff.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00")
    try:
        i = hourly["time"].index(hour)
    except ValueError:
        return None
    w = {"wind": hourly["wind_speed_10m"][i], "precip": hourly["precipitation"][i],
         "snow": hourly["snowfall"][i], "temp": hourly["temperature_2m"][i]}
    return None if any(v is None for v in w.values()) else w


def game_weather(event_games: dict[str, tuple[str, str, datetime]],
                 client: httpx.Client | None = None) -> dict[str, dict]:
    """slug -> {roof, wind, precip, snow, temp, error} for each game's home stadium. Domes get no forecast."""
    out = {slug: {"roof": STADIUMS[home][2] if home in STADIUMS else None, "error": None}
           for slug, (_, home, _) in event_games.items()}
    outdoor = [s for s, (_, home, _) in event_games.items() if out[s]["roof"] in ("open", "retractable")]
    if not outdoor:
        return out
    homes = [event_games[s][1] for s in outdoor]
    params = {"latitude": ",".join(str(STADIUMS[h][0]) for h in homes),
              "longitude": ",".join(str(STADIUMS[h][1]) for h in homes),
              "hourly": HOURLY, "wind_speed_unit": "mph", "precipitation_unit": "inch",
              "temperature_unit": "fahrenheit", "timezone": "UTC", "forecast_days": 16}
    try:
        c = client or httpx.Client(timeout=config.WEATHER_TIMEOUT)
        try:
            r = c.get(config.OPEN_METEO_URL, params=params)
            r.raise_for_status()
            data = r.json()
        finally:
            if client is None:
                c.close()
        data = data if isinstance(data, list) else [data]  # one location comes back as a bare object
        if len(data) != len(outdoor):
            raise ValueError(f"{len(data)} forecasts for {len(outdoor)} stadiums")
        for slug, loc in zip(outdoor, data):
            w = at_kickoff(loc["hourly"], event_games[slug][2])
            out[slug] |= w if w else {"error": "no forecast for the kickoff hour yet"}
    except Exception as e:
        for slug in outdoor:
            out[slug]["error"] = f"Open-Meteo: {type(e).__name__}: {e}"
    return out
