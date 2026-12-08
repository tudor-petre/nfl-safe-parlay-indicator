"""Tunable constants. See docs/SPEC.md."""

from pathlib import Path

# Stats in scope for v1 (SPEC.md "Stats in scope"); sources map their own names onto these labels.
STATS = ("PASS YDS", "PASS TD", "COMP", "ATT", "INT", "RUSH YDS", "CAR", "REC YDS", "REC", "SCRIM YDS", "ANY TD")

# Polymarket US gateway: one rate limit shared by every endpoint, about one call per 2 s sustained
# (measured 2026-12-05, docs/DATA_SOURCES.md), 429 with Retry-After 10. Calls are spaced
# proactively; a 429 still pauses every caller.
GATEWAY_MIN_INTERVAL = 2.0  # seconds between any two gateway requests
MAX_RETRY_WAIT = 10.0        # cap on any single Retry-After / backoff wait
BOOK_TIMEOUT = 5.0           # seconds per /book request (the leg opened in the detail panel: order depth)
BOOK_RETRIES = 3             # retries after a 429/5xx/timeout, then the depth panel shows the error

# Statz NFL MCP server (no key). https://statz.ai/mcp is the soccer server, not NFL.
STATZ_URL = "https://statz.ai/nfl/mcp"
STATZ_CONCURRENCY = 5  # parallel Statz calls; responses report x-ratelimit-limit 1200 (window not stated)
GRID_GAMES = 15  # team games per grid (Statz max)
STATZ_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "statz_cache"  # gitignored

# --- analytics (SPEC.md "Per-prop metrics") ---
PRIOR_MEAN = 0.80  # m: skeptical prior hit rate for p_adj
PRIOR_WEIGHT = 10  # k: prior strength, in games
# a streak game with x - T <= this is a near miss: yards 5 (pass yds 10), counts 1, TDs 0
NEAR_MISS = {"PASS YDS": 10, "PASS TD": 0, "COMP": 1, "ATT": 1, "INT": 0, "RUSH YDS": 5, "CAR": 1,
             "REC YDS": 5, "REC": 1, "SCRIM YDS": 5, "ANY TD": 0}
USAGE_RECENT = 3  # usage = last-3 average of attempts / carries / targets vs the window average

# Polymarket US taker fee coefficient (theta) by tier, docs.polymarket.us/fees
FEE_TIERS = {
    "Tier 1 (< $10k 30-day volume)": 0.11,
    "Tier 2 ($10k-$50k)": 0.10,
    "Tier 3 ($50k-$250k)": 0.09,
    "Tier 4 (>= $250k)": 0.0695,
    "API trader": 0.0695,
}
FEE_TIER = "Tier 1 (< $10k 30-day volume)"  # the user's tier

# --- UI defaults (SPEC.md "Filters", always on) ---
MIN_STREAK = 8          # games played in a row at the line, across seasons
MIN_STREAK_SEASON = 4   # ... of which at least this many this season
MAX_PRICE = 0.95        # applies to the best ask alone

# --- optional filters (SPEC.md "Filters"); toggles default off ---
USAGE_MIN_RATIO = 0.75  # unstable if last-3 average attempts / carries / targets < this x window average
SHORT_WEEK_DAYS = 4     # short week: kickoff within this many days of the team's previous game
BLOWOUT_WIN_PROB = 80.0  # percent; either side's Statz win probability
YARD_STATS = ("PASS YDS", "RUSH YDS", "REC YDS", "SCRIM YDS")
TD_STATS = ("PASS TD", "ANY TD")
# hide if projection < line + this: yards +10, TDs 0 (a projection of 2+ TDs is rare), other counts +1
PROJECTION_MARGIN = {s: 10.0 if s in YARD_STATS else 0.0 if s in TD_STATS else 1.0 for s in STATS}
INJURY_HIDE = ("Questionable", "Doubtful", "Out", "Reserve")  # "Reserve" = any reserve list (IR, PUP, NFI)
# weather: kickoff-hour forecast at the home stadium (Open-Meteo, no key); domes never, rushing legs never
WEATHER_STATS = ("PASS YDS", "PASS TD", "COMP", "ATT", "REC", "REC YDS")
WEATHER_WIND_MPH = 15.0   # flag at or above this sustained wind
WEATHER_PRECIP_IN = 0.1   # flag at or above this precipitation, inches per hour (or any snowfall)
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_TIMEOUT = 10.0    # seconds; on failure legs show weather? and the board keeps loading
# tough defense (informational): opponent's league rank on the defensive stat that matters for the leg.
# Pass side uses yards per attempt allowed (pass yds/game is skewed by game script). Statz has no rush
# yards-per-carry allowed, so the rush side is rush yds/game allowed. ATT, CAR, INT: volume stats, no flag.
DEF_STATS = {
    "PASS YDS": "opp_yards_per_pass_attempt", "COMP": "opp_yards_per_pass_attempt",
    "PASS TD": "opp_yards_per_pass_attempt", "REC": "opp_yards_per_pass_attempt",
    "REC YDS": "opp_yards_per_pass_attempt", "RUSH YDS": "opp_rushing_yards_per_game",
    "SCRIM YDS": "opp_total_offensive_yards_per_game", "ANY TD": "opp_total_points_per_game",
}
TOUGH_D_TOP_N = 5   # flag when the opponent ranks this high or better (1 = fewest allowed)
DEF_MIN_GAMES = 4   # opponent's games this season before its rank means anything ("too early" below)

# --- board ---
STAT_GROUPS = {  # the board's pill toggle (SPEC.md "UI"): All / PASS / RUSH / REC / TD
    "PASS": ("PASS YDS", "PASS TD", "COMP", "ATT", "INT"),
    "RUSH": ("RUSH YDS", "CAR", "SCRIM YDS"),
    "REC": ("REC YDS", "REC"),
    "TD": ("ANY TD",),
}
