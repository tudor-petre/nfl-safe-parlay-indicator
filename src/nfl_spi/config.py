"""Tunable constants. See docs/SPEC.md."""

from pathlib import Path

# Stats in scope for v1 (SPEC.md "Stats in scope"); sources map their own names onto these labels.
STATS = ("PASS YDS", "PASS TD", "COMP", "ATT", "INT", "RUSH YDS", "CAR", "REC YDS", "REC", "SCRIM YDS", "ANY TD")

# Polymarket US gateway: one rate limit shared by every endpoint, about one call per 2 s sustained
# (measured 2026-12-05, docs/DATA_SOURCES.md), 429 with Retry-After 10. Calls are spaced
# proactively; a 429 still pauses every caller.
GATEWAY_MIN_INTERVAL = 2.0  # seconds between any two gateway requests
MAX_RETRY_WAIT = 10.0        # cap on any single Retry-After / backoff wait
BOOK_TIMEOUT = 5.0           # seconds per /book request
BOOK_RETRIES = 3             # retries after a 429/5xx/timeout, then the leg is "price unverified"

# Statz NFL MCP server (no key). https://statz.ai/mcp is the soccer server, not NFL.
STATZ_URL = "https://statz.ai/nfl/mcp"
STATZ_CONCURRENCY = 5  # parallel Statz calls; responses report x-ratelimit-limit 1200 (window not stated)
GRID_GAMES = 15  # team games per grid (Statz max)
STATZ_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "statz_cache"  # gitignored
