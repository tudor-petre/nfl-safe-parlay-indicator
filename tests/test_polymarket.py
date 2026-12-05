import json
import math
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from nfl_spi import config
from nfl_spi.sources import polymarket_us as pm

FIX = Path(__file__).parent / "fixtures" / "polymarket"
EVENT = json.loads((FIX / "event_nfl-hou-pit-2026-12-06_trimmed.json").read_text())
BOOK = json.loads((FIX / "book_recyd.json").read_text())
LEAGUE = json.loads((FIX / "league_nfl_events.json").read_text())
BEFORE = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)  # before the 01:20 UTC Dec 7 kickoff


class FakeClock:
    """Replaces pm.time: monotonic() only moves when sleep() is called; sleeps are recorded."""

    def __init__(self):
        self.now, self.sleeps = 1000.0, []

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.sleeps.append(round(s, 6))
        self.now += s


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(pm, "time", c)
    monkeypatch.setattr(pm, "_last_request", -math.inf)
    monkeypatch.setattr(pm, "_pause_until", 0.0)
    return c


def client(handler) -> httpx.Client:
    return httpx.Client(base_url=pm.GATEWAY, transport=httpx.MockTransport(handler))


# --- parsing ---


def test_parse_event_props():
    props, skipped = pm.parse_event(EVENT["event"], BEFORE)
    assert skipped == []
    assert {p.stat for p in props} == set(config.STATS)  # one market per in-scope type, fantasy dropped
    comp = next(p for p in props if p.stat == "COMP")
    assert (comp.player_name, comp.team, comp.opponent, comp.line) == ("C.J. Stroud", "HOU", "PIT", 18)
    assert comp.dnp_rule == "LFMP"
    assert comp.market_url == "https://polymarket.us/sports/nfl/nfl-hou-pit-2026-12-06"
    assert comp.kickoff == datetime(2026, 12, 7, 1, 20, tzinfo=timezone.utc)


def test_ask_and_bid_come_from_best_quotes_not_side_price():
    m = next(m for m in EVENT["event"]["markets"] if m["slug"].endswith("recyd-tandel-gte10"))
    props, _ = pm.parse_event({**EVENT["event"], "markets": [m]}, BEFORE)
    p = props[0]
    assert p.yes_best_ask == float(m["bestAskQuote"]["value"])
    assert p.yes_best_bid == float(m["bestBidQuote"]["value"])
    assert p.spread == round(p.yes_best_ask - p.yes_best_bid, 4)


def test_no_bid_market_is_kept_with_bid_none():
    props, _ = pm.parse_event(EVENT["event"], BEFORE)
    p = next(p for p in props if p.market_slug.endswith("td-patfre-gte2"))
    assert p.yes_best_bid is None and p.spread is None and p.yes_best_ask == 0.01


def test_started_game_skipped():
    props, skipped = pm.parse_event(EVENT["event"], datetime(2026, 12, 7, 2, tzinfo=timezone.utc))
    assert props == [] and len(skipped) == 12
    assert all(s.reason.startswith("game already started") for s in skipped)


@pytest.mark.parametrize("change, reason", [
    ({"status": "MARKET_STATUS_CLOSED"}, "market not open"),
    ({"bestAskQuote": None}, "no YES ask"),
    ({"line": None}, "no line"),
    ({"metadata": {}}, "no metadata.playerName"),
    ({"description": "Will he record fewer than 18?"}, "rules text doesn't say YES"),
])
def test_skip_reasons(change, reason):
    m = {**EVENT["event"]["markets"][0], **change}
    props, skipped = pm.parse_event({**EVENT["event"], "markets": [m]}, BEFORE)
    assert props == [] and skipped[0].reason.startswith(reason)


def test_team_fix_washington():
    assert pm.team_abbr("was") == "WSH" and pm.team_abbr("hou") == "HOU"


def test_value_needed():
    assert pm.value_needed(20) == 20 and pm.value_needed(19.5) == 20


def test_parse_book_sorted():
    book = pm.parse_book(BOOK)
    asks, bids = book["asks"], book["bids"]
    assert asks == sorted(asks) and bids == sorted(bids, reverse=True)
    assert asks[0] == (0.82, 25.0)


# --- HTTP: listing, spacing, 429 ---


def test_list_events_and_fetch_props():
    def handler(req: httpx.Request):
        if req.url.path == "/v2/leagues/nfl/events":
            return httpx.Response(200, json=LEAGUE)
        if req.url.path == "/v1/events/slug/nfl-hou-pit-2026-12-06":
            return httpx.Response(200, json=EVENT)
        return httpx.Response(404, json={"code": 5})

    with client(handler) as c:
        assert [e["slug"] for e in pm.list_events(c)] == [e["slug"] for e in LEAGUE["events"]]
        props, skipped = pm.fetch_props(["nfl-hou-pit-2026-12-06", "nfl-xxx-yyy-2026-12-06"], c, BEFORE)
    assert len(props) == 12
    assert [s.slug for s in skipped] == ["nfl-xxx-yyy-2026-12-06"] and "game fetch failed" in skipped[0].reason


def test_calls_are_spaced(clock):
    with client(lambda req: httpx.Response(200, json=BOOK)) as c:
        for _ in range(3):
            pm.fetch_book("m", c)
    assert clock.sleeps == [config.GATEWAY_MIN_INTERVAL] * 2  # none before the first call


def test_429_waits_retry_after_then_succeeds(clock):
    replies = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=BOOK)])
    with client(lambda req: next(replies)) as c:
        assert pm.fetch_book("m", c)["asks"][0] == (0.82, 25.0)
    assert 7 in clock.sleeps


def test_429_wait_is_capped_and_retries_run_out(clock):
    with client(lambda req: httpx.Response(429, headers={"Retry-After": "60"})) as c:
        with pytest.raises(httpx.HTTPStatusError):
            pm.fetch_book("m", c)
    assert max(clock.sleeps) == config.MAX_RETRY_WAIT
