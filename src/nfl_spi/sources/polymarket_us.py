"""Polymarket US public market-data API (no key) -> NFL player props. See docs/DATA_SOURCES.md.

Ported from the NBA app (src/spi/sources/polymarket.py). NFL changes: market types, team abbreviations,
the DNP wording, and proactive spacing of every gateway call (events and /book share one rate limit).
"""

import logging
import math
import threading
import time
from datetime import datetime, timezone

import httpx

from nfl_spi import config
from nfl_spi.models import Prop, Skipped

GATEWAY = "https://gateway.polymarket.us"

MARKET_TYPE_TO_STAT = {
    "football_player_passing_yards": "PASS YDS",
    "football_player_passing_touchdowns": "PASS TD",
    "football_player_passing_completions": "COMP",
    "football_player_passing_attempts": "ATT",
    "football_player_interceptions_thrown": "INT",
    "football_player_rushing_yards": "RUSH YDS",
    "football_player_rushing_attempts": "CAR",
    "football_player_receiving_yards": "REC YDS",
    "football_player_receptions": "REC",
    "football_player_scrimmage_yards": "SCRIM YDS",
    "football_player_touchdowns": "ANY TD",
}
# Polymarket abbreviations that differ from the ESPN ones Statz uses (all 32 teams checked 2026-12-05).
TEAM_FIX = {"WAS": "WSH"}
DNP_LFMP = ("must participate in the game by taking at least one snap",
            "otherwise, the market will settle to the last fair market price")

log = logging.getLogger("nfl_spi.polymarket")


def team_abbr(raw: str) -> str:
    up = raw.upper()
    return TEAM_FIX.get(up, up)


def value_needed(line: float) -> int:
    """'20+' -> 20, 'over 19.5' -> 20."""
    return int(line) if line == int(line) else math.ceil(line)


def says_at_least(desc: str, line: float) -> bool:
    """YES must mean at least/over the line: "records 20 or more receiving yards", or "more than 19.5"."""
    n = f"{line:g}"
    return any(w in desc for w in (f" {n} or more ", f"more than {n} ", f"over {n} "))


def _quote(q: dict | None) -> float | None:
    return float(q["value"]) if q and q.get("value") not in (None, "") else None


# --- rate limiting: proactive spacing + one shared pause after a 429, across all threads ---

_space_lock = threading.Lock()
_last_request = -math.inf
_pause_lock = threading.Lock()
_pause_until = 0.0


def _space() -> None:
    """Wait until GATEWAY_MIN_INTERVAL has passed since the previous gateway request (any thread)."""
    global _last_request
    with _space_lock:
        wait = _last_request + config.GATEWAY_MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def _respect_pause() -> None:
    left = _pause_until - time.monotonic()
    if left > 0:
        time.sleep(left)


def _pause(seconds: float) -> None:
    global _pause_until
    with _pause_lock:
        _pause_until = max(_pause_until, time.monotonic() + seconds)


def _wait(r: httpx.Response, attempt: int) -> float:
    """429: the server's Retry-After; 5xx or no usable Retry-After: exponential backoff. Both capped."""
    try:
        wait = float(r.headers["retry-after"]) if r.status_code == 429 else 2**attempt
    except (KeyError, ValueError):
        wait = 2**attempt
    return min(wait, config.MAX_RETRY_WAIT)


def _get(client: httpx.Client, path: str, retries: int = 3, **params) -> dict:
    """GET with a capped number of retries on 429/5xx/timeouts; raises once they're used up."""
    for attempt in range(retries + 1):
        _respect_pause()
        _space()
        try:
            r = client.get(path, params=params)
        except httpx.TimeoutException:
            log.warning("%s timed out (attempt %d/%d)", path, attempt + 1, retries + 1)
            if attempt == retries:
                raise
            continue
        if r.status_code != 429 and r.status_code < 500:
            break
        wait = _wait(r, attempt)
        if r.status_code == 429:
            _pause(wait)  # every thread waits it out, including after our last try
        if attempt == retries:
            break
        log.warning("%s -> %d, waiting %.1fs (attempt %d/%d)", path, r.status_code, wait, attempt + 1, retries + 1)
        if r.status_code != 429:
            time.sleep(wait)
    r.raise_for_status()
    return r.json()


# --- events and props ---


def list_events(client: httpx.Client) -> list[dict]:
    """Every upcoming NFL game Polymarket lists (moneyline only; props need fetch_props)."""
    events, offset = [], 0
    while True:
        page = _get(client, "/v2/leagues/nfl/events", limit=50, offset=offset).get("events", [])
        events += page
        if len(page) < 50:
            return events
        offset += 50


def parse_event(event: dict, now: datetime) -> tuple[list[Prop], list[Skipped]]:
    """Turn one /v1/events/slug/{slug} payload into Props. In-scope markets that fail go to Skipped."""
    props, skipped = [], []
    teams = {team_abbr(t["abbreviation"]) for t in event.get("teams", [])}
    for m in event.get("markets", []):
        stat = MARKET_TYPE_TO_STAT.get(m.get("sportsMarketType"))
        if stat not in config.STATS:
            continue  # other market types (first TD, fantasy, ...) are out of scope, not failures
        slug = m.get("slug", "?")

        def skip(reason: str):
            skipped.append(Skipped(slug=slug, reason=reason, game_id=event.get("slug")))

        desc = m.get("description") or ""
        name = (m.get("metadata") or {}).get("playerName")
        sides = m.get("marketSides") or []
        team = team_abbr(sides[0]["team"]["abbreviation"]) if sides and sides[0].get("team") else None
        kickoff = datetime.fromisoformat(m.get("gameStartTime") or event["startTime"]).astimezone(timezone.utc)
        ask = _quote(m.get("bestAskQuote"))
        bid = _quote(m.get("bestBidQuote"))

        if not m.get("active") or m.get("closed") or m.get("status") != "MARKET_STATUS_OPEN":
            skip(f"market not open ({m.get('status')})")
        elif kickoff <= now:
            skip("game already started: in-game prices aren't comparable to pre-game streaks")
        elif not name:
            skip("no metadata.playerName")
        elif team not in teams or len(teams) != 2:
            skip(f"player team {team!r} not one of the game's teams {sorted(teams)}")
        elif m.get("line") is None:
            skip("no line")
        elif not says_at_least(desc, float(m["line"])):
            skip("rules text doesn't say YES = at least/over the line")
        elif ask is None:
            skip("no YES ask (nobody selling)")
        else:
            props.append(Prop(
                player_name=name,
                team=team,
                opponent=next(iter(teams - {team})),
                game_id=event["slug"],
                kickoff=kickoff,
                stat=stat,
                line=value_needed(float(m["line"])),
                yes_best_ask=ask,
                yes_best_bid=bid,
                spread=round(ask - bid, 4) if bid is not None else None,
                market_slug=slug,
                market_url=f"https://polymarket.us/sports/nfl/{event['slug']}",
                rules_text=desc,
                dnp_rule="LFMP" if all(p in desc for p in DNP_LFMP) else "UNKNOWN",
            ))
    return props, skipped


def fetch_event(slug: str, client: httpx.Client | None = None) -> dict:
    """One game's event payload (every market, open or resolved). Raises on failure."""
    if client is None:
        with httpx.Client(base_url=GATEWAY, timeout=30) as c:
            return fetch_event(slug, c)
    return _get(client, f"/v1/events/slug/{slug}")["event"]


def fetch_props(slugs: list[str], client: httpx.Client | None = None,
                now: datetime | None = None) -> tuple[list[Prop], list[Skipped]]:
    """Props for the given games (event slugs). A game that fails to load becomes a Skipped entry."""
    if client is None:
        with httpx.Client(base_url=GATEWAY, timeout=30) as c:
            return fetch_props(slugs, c, now)
    now = now or datetime.now(timezone.utc)
    props, skipped = [], []
    for slug in slugs:
        try:
            event = fetch_event(slug, client)
        except (httpx.HTTPError, KeyError, ValueError) as e:
            skipped.append(Skipped(slug=slug, reason=f"game fetch failed: {e}", game_id=slug))
            continue
        p, s = parse_event(event, now)
        props += p
        skipped += s
    return props, skipped


# --- order books ---


def parse_book(payload: dict) -> dict[str, list[tuple[float, float]]]:
    """/v1/markets/{slug}/book -> YES levels: bids high->low, asks (offers) low->high, as (price, contracts)."""
    md = payload["marketData"]

    def levels(rows):
        return [(float(r["px"]["value"]), float(r["qty"])) for r in rows or []]

    return {"bids": sorted(levels(md.get("bids")), reverse=True), "asks": sorted(levels(md.get("offers")))}


def fetch_book(slug: str, client: httpx.Client | None = None) -> dict[str, list[tuple[float, float]]]:
    """Order depth for one market. Raises on failure (the caller marks the leg "price unverified")."""
    if client is None:
        with httpx.Client(base_url=GATEWAY, timeout=config.BOOK_TIMEOUT) as c:
            return fetch_book(slug, c)
    return parse_book(_get(client, f"/v1/markets/{slug}/book", retries=config.BOOK_RETRIES))
