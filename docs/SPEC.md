# Spec — NFL Safe Parlay Indicator v1

Sibling of the NBA Safe Parlay Indicator. Everything not changed here works exactly as in the NBA
spec (fee, edge, p_adj, flags, combo checker and log). Sections below follow the NBA spec's order.
Facts are marked **[verified 2026-12-05]** with their source, or **[unverified]** when they still
need checking. Field-level details and the calls behind them: `docs/DATA_SOURCES.md`.
NBA reference: `~/Developer/safe-parlay-indicator` (Statz client `src/spi/sources/statz.py`,
gateway pacing `src/spi/sources/polymarket.py`).

## Goal
Show, on one page, every NFL player prop currently listed on **Polymarket US** where:
1. the player has hit **that exact line** in at least **8 consecutive games played** (adjustable),
   counted back across the season boundary within his team's last 15 games, with at least
   **4 of those games in the current season** (adjustable), and
2. the YES price (best ask) is **at or below 95¢** (adjustable),

ranked by **edge**, with enough context (streak comfort, injury status, optional filters) for the
user to pick legs himself. The board ranks single legs only; the user builds combos himself (the app
only checks and logs the combos he picks, see "Combos"). No trading, no stored keys.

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
| SCRIM YDS | `football_player_scrimmage_yards` | `rushing_yards` + `receiving_yards` (summed per game); **listed on some games only** (3 markets on HOU–PIT, none on BAL–HOU) |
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
  TD is a hit on Polymarket but a miss in our history (rare; shown as a known gap). Statz's own
  tool schema defines `touchdowns` as "Rushing and receiving touchdowns" [verified 2026-12-05 from
  the definition; not yet seen on a game with a return TD].
- Market closes 11:59 PM ET on game day; payout "usually within 25 min of market closing".
- Volume: about 2,500–4,000 player threshold markets on a full Sunday. Each event payload is ~3–4 MB.
- **YES best ask = market `bestAskQuote.value`** (= the Yes side's `quote.value`); YES best bid =
  `bestBidQuote.value`, absent when there is no bid. Matched `/book` on 6 of 6 markets. The Yes
  side's `price` is the best **bid**, falling back to the ask when there is no bid, so it is never
  used as a price. `/book` gives the order depth shown for an opened leg.
- `outcomePrices` is a JSON-encoded string (parse twice). Event slugs use the ET game date
  (`nfl-dal-sea-2026-12-07` kicks off 01:15 UTC on Dec 8).
- **Gateway rate limit** (shared by all endpoints): measured 2026-12-05, about **one call per 2 s
  sustained**. With 1 s gaps the 6th call got a 429 even after a minute's rest; with 2 s gaps 15 of
  15 succeeded. A 429 carries `Retry-After: 10`.

## Pipeline (each refresh)
1. **Props.** Fetch open NFL events from Polymarket US (public market-data API, no key) for one
   **NFL week** (default: Statz's upcoming week). The board shows **one game day** of that week at a
   time (New York date): the next day with a game not yet kicked off, then ← / → between game days
   (see "UI"); moving past a week's last game day loads the next week.
   Games already started are skipped (in-game prices aren't comparable). Games come from
   `GET /v2/leagues/nfl/events?limit=50` (upcoming games only, moneyline market only; no week
   number, so the week comes from Statz `get_upcoming_games`), then one
   `GET /v1/events/slug/{slug}` per game for its props; keep only the in-scope `sportsMarketType`s.
   A game with no market of a stat (e.g. no SCRIM YDS) simply has no legs for it.
   Normalize each to a `Prop`: `player_name, team (from the market side's team), opponent, game_id,
   kickoff, stat, line (value needed, e.g. 20 for "20+"), yes_best_ask, yes_best_bid, spread,
   market_url, rules_text, dnp_rule`.
   **Progressive load (Tudor's decision, step 6):** a refresh returns at once and loads the week's
   games one at a time in kickoff order; each game joins the board as soon as its props, grids and
   matches are in, and the Games card shows each game as queued / loading / loaded / error.
   **Pricing (Tudor's decision, 2026-12-06; replaces step 6's background book pricing):** no stake.
   Legs are priced and ranked at the event's best ask (`bestAskQuote`); `/book` is read only for the
   leg the user opens, for its order depth (5 s timeout, 3 retries). The book pass it replaces read
   76 books in ~3.5 min on week 13. Known cost: the listing has no size at the best ask, so a dust ask
   can't be flagged and shows as the ask. Live, week 13: first legs after ~6 s, 13 games in ~55 s.
   **Gateway calls are spaced out:** at least `GATEWAY_MIN_INTERVAL` (config, default 2.0 s, the
   measured safe pace) between any two gateway requests, `/book` and event calls alike, since they
   share one limit. On a 429 every caller still pauses for its `Retry-After` (capped at 10 s), as in
   the NBA app. At that pace a week of ~15 games takes ~30 s of event calls, and each book ~2 s.
2. **Match** each prop to a Statz player row by name + team (handle "Jr.", initials like "C.J.",
   "DK"). Unmatched props go to a collapsible "Unmatched" section. Statz's team grid hides players
   with fewer than 5 games for that team, so a rookie or newly signed player shows as
   "Unmatched: fewer than 5 games with team".
3. **Stats.** Statz NFL has **no per-player game-log tool** (the NBA connector has one). Game
   history comes from `get_team_game_by_game(team, stat, last=15)`: a grid of every player's figure
   in each of the team's last 15 games (regular season and playoffs, across seasons), with a blank
   for a game he didn't play and 0 for a game he played with nothing recorded [verified 2026-12-05:
   WRs with no carries show 0]. A player with no figure anywhere in the window has **no row** in that
   grid (a QB in the receiving grid). Values can be negative (rec yds). Sub-values give carries
   (rushing grids) or targets (receiving grids) per game; count grids have none.
   - Calls: one per (team, stat) needed by that week's props, at most 2 × 10 per game.
   - **Cache** each grid on disk keyed by (team, stat, team's last game id). A grid only changes
     after that team plays, so the full set (~250 calls) is fetched once per week, and later
     refreshes reuse it.
   - Injuries: `get_injuries(team)` for the teams on the slate, every refresh (not cached).
   - Games, kickoffs and win probabilities: `get_upcoming_games(week)`, once per refresh.
   - Projections: `get_player_projections(team, limit=25)`, one call per team on the slate, every
     refresh. Its structured `projected` values cover every v1 stat, **including completions and
     attempts** [verified 2026-12-05]; SCRIM YDS = rush + rec yds, ANY TD = rush + rec TDs. A player
     or stat with no projection shows `projection?`.
   - All Statz access lives in `src/nfl_spi/sources/statz_nfl.py`, so a switch to the fallback
     touches one file.
   - Weather: one Open-Meteo call per refresh (`src/nfl_spi/sources/open_meteo.py`, free, no key),
     alongside injuries and projections, for every game's home stadium that isn't a dome
     (`src/nfl_spi/stadiums.py`: coordinates and roof per team). It's kept on the refresh and never
     refetched when filters change. If it fails, the board keeps loading and affected legs show `weather?`.
   - Defensive ranks: 5 Statz calls per refresh, alongside injuries and projections
     (`get_team_stat_leaders`, limit 32, for the 4 stats in `config.DEF_STATS`, plus `get_standings` for
     games played). Kept on the refresh. If they fail, the board keeps loading and no leg is flagged.
4. **Analytics** per prop (below).
5. **Filter + rank + render.**

**How the app gets Statz data.** An MCP connector serves Claude, not a running web app. The app
calls the Statz NFL MCP server itself, as an MCP client over HTTP (Python `mcp` SDK), the same way
the NBA app's `src/spi/sources/statz.py` calls Statz NBA. [verified 2026-12-05] That client works
unchanged against **`https://statz.ai/nfl/mcp`** with no key (server `statz-nfl` 1.0.0; results in
`structured_content`). `https://statz.ai/mcp` is the Statz soccer server, not NFL. Responses carry
`x-ratelimit-limit: 1200` (window not stated). The NBA open item applies here too: Statz's terms
on scripted use of the MCP endpoint are unclear (Tudor is asking support@statz.ai). In a public
repo, no token or private endpoint detail is committed, and Statz test fixtures are synthetic
(invented players and numbers in the real JSON shape), as in the NBA repo.

**Fallback source:** `nflreadpy` (nflverse, PyPI, v0.1.5; successor of the archived `nfl_data_py`).
Free per-player weekly stats for every game and season, plus **snap counts**, which would answer
"did he take a snap" exactly. Use it if Statz access is refused or its grid proves unreliable. It
updates after games rather than live [unverified: exact lag].

## Per-prop metrics

Let the player's games played, newest first, within his team's last 15 games be `x_1..x_n` (n ≤ 15),
and `T` the value needed.

**Games played only.** A blank cell = didn't play (doesn't break or extend a streak). A game counts
as played if the player has a non-blank cell in **any** grid fetched for his team that week
(a 0 is a game played [verified 2026-12-05]; a missing row says nothing either way).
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

**Fee, cost, edge, featured leg:** as the NBA spec after its combo change: no stake, θ·p·(1−p) fee on
the best ask with θ from `config.py` (default 0.11); cost = best ask + fee; edge = p − cost. Featured =
best non-Out, positive-edge leg, picked once every game has loaded.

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
- **Projection check:** hide if Statz projection < `T` + tolerance (yds: 10, TDs (PASS TD, ANY TD): 0,
  other counts: 1). TDs use 0 because a +1 tolerance would need a projected 2+ TDs for a 1+ leg,
  which flagged nearly every TD leg (week 13, 2026).
- **Hide injury-listed players** (statuses editable; default Questionable / Doubtful / Out / reserve
  lists; the injury column itself stays visible).
- **Weather:** flag/hide PASS YDS, PASS TD, COMP, ATT, REC and REC YDS legs when the forecast for
  the kickoff hour (the UTC hour that contains kickoff) at the home stadium has wind ≥ 15 mph, or
  precipitation ≥ 0.1 in/hr, or any snowfall. Rushing and other legs are never flagged. Domes are never
  flagged; a retractable roof shows `weather?` (it may be closed), as does an open stadium without a
  forecast (Open-Meteo down, or the kickoff hour not covered yet). Thresholds live in config.
  The explanation is in plain words, with the numbers in brackets: wind < 10 mph light wind, 10–14 breezy, 15–24
  windy (affects deep passes), 25+ very windy (affects all passing and kicking); rain < 0.1 in/hr light,
  0.1–0.3 steady (wet ball), > 0.3 heavy; snow; below 32°F freezing. Wording only: it doesn't move the thresholds.
  Known gap: neutral-site and international games use the home team's stadium, because neither
  Polymarket nor Statz gives a venue.
- **Min hit rate (toggle, default off; 70–100% in 5-point steps, 70% when switched on):** hide legs whose
  hits / games (`hit_rate`: his games played within the team's last 15, across seasons, the "11/13" on the
  board) is below the value. Compared unrounded, so 69.6% is hidden at 70%; a leg without a hit rate is
  hidden while it is on. Not p_raw (always 100% on the board) and not p_adj.
- **Tough defense (informational, default off: "Hide legs vs top-5 D"):** flag when the opponent ranks
  top 5 (`TOUGH_D_TOP_N`) this season on the defensive stat for the leg: PASS YDS, COMP, PASS TD, REC,
  REC YDS → yards per pass attempt allowed (not pass yds/game, which game script skews); RUSH YDS →
  rush yds/game allowed (Statz has no yards per carry allowed); SCRIM YDS → total yds/game allowed;
  ANY TD → points/game allowed. ATT, CAR, INT: no flag. Rank = 1 + teams with a strictly lower value, so
  ties (Statz rounds) share a rank. Under 4 games this season (or Statz still answering last season):
  no flag, "too early". Yellow icon (like usage; red > orange > yellow > grey) with a small "D" in its
  corner. The popover gives each reason its own bold label and a divider; tough defense lists the
  opponent's full name, rank (tied if shared), value vs the plain league mean of the 32 teams, the leg's
  stat, games played (when known) and "info only". Unflagged legs show the same lines in the detail panel.
  Written to the combo log as `opp_def_stat` / `opp_def_rank` (older rows empty). Never touches p, edge
  or ranking.
- **One leg per game** (display grouping only): highlight the best-edge leg per game.

Every flag is computed and shown in the Flags column whether or not its filter is on; a flag that
can't be computed shows as `name?` and never hides a leg.

## UI
**Dark theme** throughout (page, cards, inputs, scrollbars), in the structure of the ESPN pages in
`design-ref/` (local only, gitignored): a bold page title, card sections with a heading, compact game
rows with team rows, dense tables with small uppercase column headers and light row dividers. No NFL
or team logos or branding: teams are text (nickname + abbreviation), with **team colour accents**: a
thin two-tone stripe in the team's official primary and secondary colours (plain colour values) on
each game row's teams, on each leg (its team) and in Featured / the leg detail. Favicon: a plain
football icon.
- Header card: page title, "Week N · game day", source pills (Polymarket ✓/✗, Statz ✓/⚠/✗), last
  refreshed time (New York), **Refresh** (reloads the week, keeps the day). No week box, no day filter.
- Left: **Featured** on top and larger (team accent, player, leg in large type, big edge badge, price
  boxes, streak, last 10, injury, and its flag explanations listed). Below it the **Games** card for
  the shown game day: "← Sunday, December 6 →", one row per game (kickoff
  time, load status, away / @ home with Statz projected points and win %); clicking a loaded game
  shows only its legs. ← / → move between game days: never before today; → past the week's last game
  day loads the next week; ← on the first day of a later week goes back to the previous week's last
  day. Changing the day changes the board legs.
- Right: tabs **Board / Results / Skipped**. Board: pill toggle **All / PASS / RUSH / REC / TD**,
  collapsible Filters panel ("Advanced": k, m, near-miss tolerances, fee tier; a **Safer** tick box
  that highlights, never hides, legs whose ask + edge (adj) / 100 is 0.88 or higher, i.e. roughly
  p_adj − fee ≥ 0.88: tinted row with a blue edge and a "Safer" label), ranked table of the
  shown day's legs. Columns, in order: a tick box (for the combo checker), rank, player (team accent; team vs opp · kickoff), leg,
  **injury**, **flag icon**, best ask, edge (adj) badge, streak (with "N this yr"), last 10 as hit/miss
  squares (season break marked), hits/games, comfort. Fee, cost, raw edge, p_raw, p_adj
  and usage are shown only in the leg detail. **Injury and the flag icon are on screen without
  horizontal scrolling at 1440 px** (the whole table fits at 1440 px). Out rows dimmed at the bottom.
  - **Flag icon:** one per leg, coloured by its most serious flag: **red** = injury-listed (wins over
    everything), **orange** = Statz projection below the line (alone or with usage), **yellow** =
    usage dropping only, **grey** = only other flags (short week, blowout risk, team mismatch) or flags that can't be computed;
    a leg whose only flag is weather gets its own blue-grey: **Bad weather** #868CAB, **Weather?** #6790BB
    (Tudor's #4C516D / #436B95, lightened to 4.5:1 on the popover and hover backgrounds); no icon without flags. Clicking it opens a popover that
    explains each flag in plain words with the numbers behind it (e.g. usage 0.62× vs the 0.75×
    threshold); the leg detail lists the same explanations in a Flags card.
  - **Edge (adj) badge:** background on a continuous scale by size: dim to saturated green for
    0 → +20 points, dim to deep red for 0 → −10; the signed number is always written (white text
    kept readable).
- Row click → leg detail (as NBA): price block, order depth, stat-minus-line chart per game, every
  number, his game-by-game for the prop's stat with usage sub-values, market rules.
- Data loads on page open and fills in game by game (progress shown); per-player and per-game errors don't break the page. A day whose games are
  loaded with no props says Polymarket hasn't listed them yet (about 4 days before kickoff).
- Projections apply only to Statz's current week; a later week's legs show `projection?`.

## Combos (v1.2): checker and log of combos already placed
Ported from the NBA app (its PR #2). The user places Polymarket US combos himself. The app evaluates
and records only the legs he ticks: it never suggests, ranks or auto-selects combos.
- **Pre-bet checker:** tick legs on the board (plus optional manual legs), enter the quoted multiplier.
  Shows P(all hit) = ∏ p_adj, fair multiplier = 1 / ∏ p_adj, EV per $1 = ∏ p_adj × multiplier − 1.
  Any leg without p_adj → the three numbers are "—". **Same game** (same New York game day and the
  same two teams, either side) → the numbers are marked **rough** (≈), with a note: NFL legs in one
  game move together (a QB and his receivers, both offenses in a shootout), more than NBA legs. Two
  legs on the same player (e.g. REC and REC YDS) get their own note. **Log as placed** opens the form.
- **Combo log:** `data/combos.csv` (one row per combo: combo_id, placed_at, cost $, multiplier at
  placement, status, payout, P&L, note) + `data/combo_legs.csv` (one row per leg: the leg's ask, fee,
  cost, p_raw, p_adj, edges, streak, injury, flags as of logging, read server-side, never from the
  browser; then its settlement, `settlement_px` and `lfmp`). Only the placement multiplier is stored.
  Combos can be edited (cost, multiplier, note, remove a leg, add a manual leg) or deleted; a combo
  keeps at least 2 legs.
- **Manual legs** (placed, not on the board): player, stat, line, game day. The player is found with
  Statz search; his game with Statz `get_upcoming_games` (the current week, then the weeks either
  side; a final game has no kickoff in Statz, so it's taken on its week); the market with one
  Polymarket event call (`nfl-{away}-{home}-{date}`, Polymarket's team codes) matched on player, stat
  and line. Before kickoff, p_raw / p_adj / streak come from his team grids as on the board; the ask
  (and so the edge) only while the market is open. A found market makes the leg settle from
  Polymarket like a board leg; without one it settles from Statz or by hand.
- **Settlement** (Polymarket US Combos FAQ, DATA_SOURCES.md): payout = cost × multiplier × ∏ leg
  values; hit = 1, miss = 0, void = its LFMP. A leg is void in the NFL when the player takes no snap
  (inactive) or the game is postponed more than 48 h; Polymarket then resolves its market between 0
  and 1. Each leg settles as below. Any miss → **lost** (payout 0). All hit → **won**. A void leg and
  no miss → **needs review**: Polymarket's resolved price is kept as `settlement_px` and offered as a
  suggestion; the user confirms or types the LFMP, never applied automatically (no NFL void seen yet).
  Otherwise **pending**: a Thursday-to-Monday combo waits for Monday night ("waiting on" shown).
  A leg neither source can settle gets hit / miss / void buttons once its game has kicked off; a void
  by hand with a price confirms that price as its LFMP.
- **Results tab:** combo summary (record, cost, payout, P&L, ROI = P&L / cost over settled combos;
  review and pending counted apart); per combo its legs, the multiplier got vs the fair one (rough
  when legs share a game), what it waits on; leg calibration by p_adj and p_raw over every combo leg
  and every old single pick, with a filter (all / combo / single); the old single-pick log below as
  history.

## Pick log (v1.1, history only)
Single picks were logged to `data/picks.csv` before combos ("Log pick" in the leg detail, now
removed); the file is kept, shown in Results, still settled, and can be settled by hand.
Settlement of a leg (single picks and combo legs), NFL-specific:
Runs on page load and on Refresh (as in the NBA app), for legs whose game has kicked off; settlement
errors show as warnings and leave those legs as they were:
- **Primary: Polymarket's own result**, from one event call per game (every market's `status` and
  `outcomePrices`; `GET /v1/markets/{slug}/settlement` gives the same). Resolved YES 1 = hit
  (P&L 1 − cost), 0 = miss (−cost), anything else = void at that price (P&L price − cost); a leg
  logged without a price (manual) has no per-leg P&L. No void seen yet, so its exact value is
  [unverified]. Verified live 2026-12-05 on BAL–HOU: a 1 and a 0.
- **Until Polymarket resolves:** Statz grid, once it has the game. Value present → hit/miss on it
  (`settled_by: statz`). Blank → **stays pending** with "did he play?", never guessed: a blank can
  be a special-teams-only snap, which is a real miss on Polymarket, not a void. Statz-settled picks
  are re-checked on later runs and **Polymarket's result replaces Statz's** once resolved.
- **By hand:** Hit / Miss / Void buttons on pending legs (a single pick's void = refund, P&L 0).
- Single-pick history in Results: record, hit rate, P&L per contract, every pick with how it was
  settled. Calibration buckets (<80, 80–85, 85–90, 90–95, 95–100 %) by p_adj and p_raw cover hit /
  miss legs only (voids and pending left out).

## Repo and stack
New **public** GitHub repo (Tudor's explicit choice), `nfl-safe-parlay-indicator`. Same stack as the
NBA app's final state: FastAPI `api.py` + React/Vite/Tailwind frontend, `uv` for Python, pytest.
`docs/SPEC.md` (this file) and `docs/DATA_SOURCES.md` are the source of truth. Public-repo hygiene:
`.env` and `data/` gitignored, no tokens, no Statz endpoint secrets.

## Out of scope
A combo builder, combo suggestions or auto-selection (the checker evaluates only ticked legs).
Placing trades. Storing any keys. Fantasy-point, longest-reception and
first-TD markets (v1). Weather. Sports other than NFL.
