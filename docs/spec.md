# Spec — NFL Safe Parlay Indicator v1 (DRAFT, awaiting Tudor's approval)

Sibling of the NBA Safe Parlay Indicator. Everything not changed here works exactly as in the NBA
spec (fill walk, fee, edge, p_adj, flags, pick log). Sections below follow the NBA spec's order.
Facts are marked **[verified 2026-12-05]** with their source, or **[unverified]** when they still
need checking in the build's first step.

## Goal
Show, on one page, every NFL player prop currently listed on **Polymarket US** where:
1. the player has hit **that exact line** in at least **8 consecutive games played** (adjustable),
   counted back across the season boundary within his team's last 15 games, with at least
   **4 of those games in the current season** (adjustable), and
2. the YES price (best ask) is **at or below 95¢** (adjustable),

ranked by **edge**, with enough context (streak comfort, injury status, optional filters) for the
user to pick legs himself. Single legs only: no combos, no trading, no stored keys.

**Stats in scope for v1** (the Polymarket US `sportsMarketType` → the Statz grid stat):

| Board label | Polymarket US type | Statz `get_team_game_by_game` stat |
|---|---|---|
| PASS YDS | `football_player_passing_yards` | `passing_yards` |
| PASS TD | `football_player_passing_touchdowns` | `passing_touchdowns` |
| COMP | `football_player_passing_completions` | `completions` |
| ATT | `football_player_passing_attempts` | `passing_attempts` |
| INT | `football_player_interceptions_thrown` | `interceptions_thrown` |
| RUSH YDS | `football_player_rushing_yards` | `rushing_yards` |
| CAR | `football_player_rushing_attempts` | `carries` |
| REC YDS | `football_player_receiving_yards` | `receiving_yards` |
| REC | `football_player_receptions` | `receptions` |
| SCRIM YDS | `football_player_scrimmage_yards` | `rushing_yards` + `receiving_yards` (summed per game) |
| ANY TD | `football_player_touchdowns` | `touchdowns` (rushing + receiving) |

Out of scope for v1, listed in "Skipped" with the reason: fantasy points PPR (needs fumbles, 2-pt
conversions and ESPN's scoring; Statz has no fantasy grid), longest reception (no Statz stat),
first TD / team first TD / most passing yards (winner-type markets, not "N+" thresholds). The stat
list lives in `config.py` so these can be added later.

## What Polymarket US lists, and how it settles [verified 2026-12-05]
Source: the public event endpoint `GET https://gateway.polymarket.us/v1/events/slug/{slug}`
(e.g. `nfl-hou-pit-2026-12-06`, 716 markets; `nfl-sf-nyg-2026-12-06`, 655 markets), its market
rules text, and docs.polymarket.us/faqs/sports-faqs.
- Every NFL game carries player props, not only prime-time games. Props were listed about 4 days
  before kickoff (created Dec 2 for a Dec 6 game).
- Lines are whole-number "N or more" ladders, field `line` (e.g. pass yds 125, 150 … 325 in steps of
  25; rec yds 10, 20 … 110; receptions 1–7; rush attempts 4/8/12…; anytime TD 1, 2, 3). Typical
  ladder: 3–9 rungs per player per stat. Question text: "Will Dalton Schultz record 20+ receiving yards?"
- Each market side carries the player's `teamId` / team, so team matching doesn't depend on names.
- `feeCoefficient` = 0.11 on every market checked (the entry-tier θ).
- **Did not play:** "The listed player must participate in the game by taking at least one snap on
  offense, defense, or special teams, with a snap nullified by penalty counting; otherwise, the
  market will settle to the last fair market price." One special-teams snap counts as playing.
- **Early exit:** settles on the official box score (whatever he recorded counts).
- **Stat corrections:** "stat corrections enforced after settlement will not count."
- **Overtime** counts. **Postponed** beyond 48 h of the original kickoff → last fair market price.
- **Anytime TD** counts touchdowns "excluding passing touchdowns": rushing, receiving and any
  return or fumble-recovery TD. Statz's `touchdowns` grid is rushing + receiving only, so a return
  TD is a hit on Polymarket but a miss in our history (rare; shown as a known gap).
- Market closes 11:59 PM ET on game day; payout "usually within 25 min of market closing".
- Volume: about 2,500–4,000 player threshold markets on a full Sunday. Each event payload is ~3–4 MB.
- **[unverified]** Which event-payload field is the YES best ask. Each side has `price` and
  `quote.value` (e.g. Yes 0.56 / quote 0.60). Confirm against `/book` the way the NBA build did;
  `/book` stays the source of truth for fills.

## Pipeline (each refresh)
1. **Props.** Fetch open NFL events from Polymarket US (public market-data API, no key) for one
   **NFL week**. Default week = the earliest week with a game not yet kicked off. A week picker
   overrides it, and a **day filter** (Thu / Sat / Sun / Mon, default all) narrows the board.
   Games already started are skipped (in-game prices aren't comparable). One event call per game
   (honoring 429 `Retry-After` as in the NBA build); keep only the in-scope `sportsMarketType`s.
   Normalize each to a `Prop`: `player_name, team (from the market side's team), opponent, game_id,
   kickoff, stat, line (value needed, e.g. 20 for "20+"), yes_best_ask, yes_best_bid, spread,
   market_url, rules_text, dnp_rule`. Order books (`/book`) only for legs that pass the filters,
   exactly as in the NBA spec.
2. **Match** each prop to a Statz player row by name + team (handle "Jr.", initials like "C.J.",
   "DK"). Unmatched props go to a collapsible "Unmatched" section. Statz's team grid hides players
   with fewer than 5 games for that team, so a rookie or newly signed player shows as
   "Unmatched: fewer than 5 games with team".
3. **Stats.** Statz NFL has **no per-player game-log tool** (the NBA connector has one). Game
   history comes from `get_team_game_by_game(team, stat, last=15)`: a grid of every player's figure
   in each of the team's last 15 games (regular season and playoffs, across seasons), with a blank
   for a game he didn't play and 0 for a game he played with nothing recorded. Sub-values give
   targets, carries or attempts per game.
   - Calls: one per (team, stat) needed by that week's props, at most 2 × 10 per game.
   - **Cache** each grid on disk keyed by (team, stat, team's last game id). A grid only changes
     after that team plays, so the full set (~250 calls) is fetched once per week, and later
     refreshes reuse it.
   - Injuries: `get_injuries(team)` for the teams on the slate, every refresh (not cached).
   - Games, kickoffs and win probabilities: `get_upcoming_games(week)`, once per refresh.
   - Projections: `get_player(player)` "next game" projection (rec, rec yds, rush yds, TDs; pass
     yds for QBs [unverified]) only for legs that pass the filters; `projection?` where missing.
   - All Statz access lives in `sources/statz_nfl.py`, so a switch to the fallback touches one file.
4. **Analytics** per prop (below).
5. **Filter + rank + render.**

**How the app gets Statz data.** An MCP connector serves Claude, not a running web app. The app
calls the Statz NFL MCP server itself, as an MCP client over HTTP (Python `mcp` SDK), the same way
the NBA app's `sources/statz.py` calls Statz NBA. The NBA open item applies here too: Statz's terms
on scripted use of the MCP endpoint are unclear (Tudor is asking support@statz.ai). In a public
repo, no token or private endpoint detail is committed.

**Fallback source:** `nflreadpy` (nflverse, PyPI, v0.1.5; successor of the archived `nfl_data_py`).
Free per-player weekly stats for every game and season, plus **snap counts**, which would answer
"did he take a snap" exactly. Use it if Statz access is refused or its grid proves unreliable. It
updates after games rather than live [unverified: exact lag].

## Per-prop metrics

Let the player's games played, newest first, within his team's last 15 games be `x_1..x_n` (n ≤ 15),
and `T` the value needed.

**Games played only.** A blank cell = didn't play (doesn't break or extend a streak). Because a blank
can also mean "no figure" for a player who played without touching the stat, a game counts as
played if the player has a non-blank cell in **any** grid fetched for his team that week
[unverified: confirm in step 1 that a WR with 0 carries shows 0, not blank, in the rushing grid].
For SCRIM YDS a game is played if either grid has a value; blanks count as 0 in the sum.
"Games missed in window" (team games he didn't play) is a display column only.

- **Streak length** `s`: consecutive most-recent games played with `x_i >= T`, crossing the season
  boundary. `s_season`: how many of those are this season. Display e.g. "9 (6 this yr)";
  "15+" if the streak spans the whole window.
- **Window hit rate** `h/n` over the window.

**Probability estimates — unchanged from NBA:** `p_raw = 1.0` (active streak),
`p_adj = (h + a) / (n + a + b)`, `a = k·m`, `b = k·(1 − m)`, `m = min(0.80, h/n)`, `k = 10`.
With n ≤ 15 the prior weighs about as much as the data, which is intended here. Examples:
8/8 → 0.889; 12/12 → 0.909; 13/15 → (13 + 8)/25 = 0.84.

**Stake fill, fee, cost, edge, featured leg:** exactly as the NBA spec (stake $20, walk the `/book`
asks, θ·p·(1−p) fee with θ from `config.py`, default 0.11; edge = p − (fill + fee); thin / price
unverified handling; Featured = best non-Out, verified, positive-edge leg).

**Streak comfort:** as NBA (`min_margin`, `avg_margin`, `std`, `near_misses`, `comfort_score`).
Near-miss tolerance per stat in config: yards stats ≤ 5 yds (pass yds ≤ 10), counts ≤ 1, TDs 0.

**Context columns (always shown):**
- **Injury status** from Statz: Healthy (not listed) / Questionable / Doubtful / Out, plus reserve
  lists (Injured reserve, PUP, NFI) shown as such; the note in its own column and in the detail
  panel. Always visible, never a toggle. Out / IR → row greyed and moved to bottom.
- Settlement if he doesn't play (`dnp_rule`: "no snap → last fair market price").
- Statz projection for the stat and `projection − T` (`?` if Statz has none for that stat).
- Usage: last-3 average of targets / carries / pass attempts vs window average.

## Qualifying rule for a 17-game season (decision for Tudor)

The NBA rule (15 straight games inside a 30-game window) can't work: a starter has at most 17
regular-season games, and Statz shows the last 15 team games.

Criteria: (a) enough games for `p_adj` to mean something; (b) recent games describe the current
role; (c) the board isn't empty in a normal week; (d) keeps the NBA rule's meaning (`p_raw` =
active streak); (e) works with the data Statz actually returns.

| Option | (a) sample | (b) recency | (c) non-empty | (d) NBA meaning | (e) data |
|---|---|---|---|---|---|
| A. Shorter streak, this season only (e.g. 6) | weak: 6 games | good | empty weeks 1–6 | kept | yes |
| B. Hit rate incl. last season (e.g. ≥ 90% of last ≥ 10) | good | mixed | good | **changes** `p_raw` | yes |
| C. Min-games floor alone | — | — | — | not a rule by itself | yes |
| **D. Streak ≥ 8 across seasons + ≥ 4 this season (recommended)** | ok: ≥ 8 | ok: floor forces this-year evidence | good from ~week 4 | kept | yes, 15-game grid |

**Recommendation: D.** It keeps the NBA definition (an unbroken streak, `p_raw` = 100%), gets 8+
games by reaching into last season (and playoffs), and the this-season floor stops a role that
changed in the off-season (new QB, new team, depth chart) from qualifying on last year's games
alone. Players who changed teams only have games with their current team in the grid, which is the
relevant role anyway. Option B is reasonable too (one bad game doesn't kill a leg) but it changes
what `p_raw` means, which is a rule change. Its information is still visible: the `h/n` column.
Known costs of D: in weeks 1–3 the this-season floor empties the board unless lowered (slider);
streak rules favour the bottom rungs of each ladder, which are usually priced above 95¢ anyway.
**Not backtested.** The thresholds (8 / 4) are judgment. Build step 1 includes a backtest on
2024–2025 nflverse data to check how often qualifying legs hit the next game before locking them.

## Filters (toggles, default off unless noted; thresholds editable)
- **Min streak** slider (default 8), **min games this season in streak** (default 4),
  **max price** slider (default 0.95). Always on.
- **Stats** multiselect (the v1 stats above; default all).
- **Usage stability** (replaces NBA minutes stability): hide if last-3 average targets / carries /
  pass attempts < 0.75 × window average.
- **Short week** (replaces back-to-back): flag/hide players whose team plays on ≤ 4 days' rest
  (e.g. Thursday after Sunday).
- **Blowout risk:** flag/hide if either side's Statz win probability ≥ 80%.
- **Projection check:** hide if Statz projection < `T` + tolerance (yds: 10, counts: 1).
- **Hide injury-listed players** (statuses editable; default Questionable / Doubtful / Out / reserve
  lists; the injury column itself stays visible).
- **One leg per game** (display grouping only): highlight the best-edge leg per game.

Every flag is computed and shown in the Flags column whether or not its filter is on; a flag that
can't be computed shows as `name?` and never hides a leg.

## UI
Same layout as the NBA app, plain functional styling until Tudor directs the look:
- Header: last refreshed time (New York), **Refresh**, source pills (Polymarket ✓/✗, Statz ✓/✗),
  **week picker** and **day filter**.
- Left: **Featured** card and **Games** card (kickoff or status, teams, Statz projected score and
  win %); clicking a game filters the board.
- Right: tabs **Board / Results / Skipped**. Board pill toggle **All / PASS / RUSH / REC / TD**,
  collapsible Filters panel ("Advanced": k, m, near-miss tolerances, fee tier), ranked table: rank,
  player + team (team vs opp, kickoff), leg, best ask, fill (* = thin), fee, edge (adj) badge, edge
  (raw), streak ("9 (6 this yr)"), last 10 games as hit/miss squares (season break marked), hits/games,
  comfort, usage, injury, flags. Out rows greyed at the bottom.
- Row click → leg detail (as NBA): price block, order depth, stat-minus-line chart per game, every
  number, his game-by-game for the prop's stat with usage sub-values, market rules.
- Data loads on page open, loading state while fetching, per-player errors don't break the page.

## Pick log (v1.1)
As the NBA spec (`data/picks.csv`, gitignored; same fields; no double logging), with NFL settlement:
- **Primary: Polymarket's own settlement** via `GET /v1/markets/{slug}/settlement` (Get Market
  Settlement) [unverified: confirm it is public without a key]. 1.00 = hit, 0.00 = miss, anything
  else = void at last fair market price (P&L recorded at that price minus cost).
- **Fallback when that isn't available:** Statz grid. Value present → hit/miss on it. Blank →
  **stays pending** with "did he play?", never guessed: a blank can be a special-teams-only snap,
  which is a real miss on Polymarket, not a void. A manual Hit / Miss / Void button resolves it.
- Results tab: record, hit rate, staked, P&L, P&L per $1, calibration buckets by p_raw and p_adj.

## Repo and stack
New **public** GitHub repo (Tudor's explicit choice), `nfl-safe-parlay-indicator`. Same stack as the
NBA app's final state: FastAPI `api.py` + React/Vite/Tailwind frontend, `uv` for Python, pytest.
`docs/SPEC.md` (this file) and `docs/DATA_SOURCES.md` are the source of truth. Public-repo hygiene:
`.env` and `data/` gitignored, no tokens, no Statz endpoint secrets.

## Out of scope
Building or pricing combos. Placing trades. Storing any keys. Fantasy-point, longest-reception and
first-TD markets (v1). Weather. Sports other than NFL.
