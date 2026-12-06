# NFL Safe Parlay Indicator

A personal research tool for NFL player props on **Polymarket US**. It finds props where the
player has hit that exact line in a long run of recent games, then ranks those single legs by
**edge**: estimated probability minus what the leg really costs (fill price + taker fee).

It never places orders, never needs a key and never builds combos. You pick the legs.

> **Research tool, not betting advice.** Streaks are not guarantees, and the edge estimate is
> unvalidated until enough logged picks have settled (see the Results tab). Polymarket US is
> available only in some locations and to users above a minimum age; check that you're allowed to
> use it before trading anything you see here.

## Quick start

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 22 with npm.

```
git clone https://github.com/tudor-petre/nfl-safe-parlay-indicator.git
cd nfl-safe-parlay-indicator
uv run python api.py      # then open http://localhost:8000
```

The first start runs `npm install` and `npm run build` in `web/` for you; later starts rebuild
only when `web/src` changed. If port 8000 is busy: `lsof -ti :8000 | xargs kill`.

```
uv run pytest             # 136 tests, no network needed
```

### Data sources (no accounts or keys)

| Source | Used for | Access |
|---|---|---|
| Polymarket US public market-data API | Props, best bid/ask, order books, settled results | Public, no key. One shared rate limit of about one request per 2 s; the app spaces every call 2 s apart and waits out a 429's `Retry-After` (10 s) |
| Statz NFL MCP server (`https://statz.ai/nfl/mcp`) | Team game-by-game grids (game history), injuries, the week's games and win chances, projections | Free, no key |

**Statz terms:** Statz's terms don't mention the MCP endpoint and forbid "automated bots or
scripts". Written confirmation from Statz is pending. If you run this tool, you are responsible
for using Statz within its terms.

## How it's built

`api.py` (FastAPI) serves JSON from the `nfl_spi` package (`src/nfl_spi/`) and the built React app
in `web/` (Vite, TypeScript, Tailwind).

- Frontend work: `uv run python api.py --no-build` in one shell and `npm --prefix web run dev` in
  another (Vite proxies `/api`).
- After editing Python code (`api.py`, `src/nfl_spi/`), restart the server.
- Test fixtures in `tests/fixtures/` are used only by the tests: trimmed real Polymarket responses,
  and **synthetic** Statz responses (real shape, invented names and numbers). The app never reads
  them; it always fetches live data.
- Statz team grids are cached in `data/statz_cache/` (gitignored), keyed by team, stat and the
  team's last game, so a grid is fetched again only after that team plays.
- `NFL_SPI_PICKS_PATH=/tmp/x.csv` points the pick log somewhere else.

### When data is fetched

- On page open and on **Refresh**: the app loads one NFL week (Statz's upcoming week by default),
  one game at a time in kickoff order, and the board fills in as each game arrives. Measured on
  week 13: first legs after about 6 s, all 13 games in about 55 s. A Refresh stops the previous
  refresh's loading and pricing straight away.
- Legs are ranked at the event's best ask first. Order books are then read in the background, about
  one every 2 s, only for the legs that pass the filters on the shown game day (strongest first)
  and for a leg you open; each one re-prices and re-ranks its leg. 75 books take about 3.5 minutes.
- Filters and Advanced settings re-score the same fetch; they never refetch.
- The board shows **one game day** at a time: the next day with a game not yet kicked off. The ←
  → arrows in the Games card move between game days, never before today; → past the week's last
  game day loads the next week. Polymarket lists props about 4 days before kickoff; a day with
  none yet says so.

## Layout

- **Featured** (left, top): the best leg of the shown game day by edge with current filters. Never
  an Out player, and only a leg with an order-book price and a positive edge. Shown once the
  week's games have loaded and the shown day's order books have been read.
- **Games** (left): "← Sunday, December 6 →", then each game's kickoff, load status, teams with
  their colour accent, Statz projected points and win chance. Click a loaded game to show only its
  legs.
- **Board / Results / Skipped** tabs (right). Board has the All / PASS / RUSH / REC / TD pill, a
  collapsible Filters panel (min streak, min this season, max price, stake, ranking, stats, flags
  to hide, the **Safer** tick box, Advanced) and the table below.

Dark theme throughout. Teams appear as text with a thin stripe in their colours; no logos.

## Stats and lines

Every leg is a whole-number "N or more" line, as Polymarket US lists them. Ladders seen in week 13:

| Pill | Stats | Example ladder |
|---|---|---|
| PASS | PASS YDS, PASS TD, COMP, ATT, INT | pass yds 100–350 by 25; pass TD 1–4; completions 14–26 by 2; attempts 24–40 by 4; INT 1–2 |
| RUSH | RUSH YDS, CAR, SCRIM YDS | rush yds 5–50 by 5, then by 10 to 130; carries 4–24 by 4; scrimmage yds 20–160 by 20 |
| REC | REC YDS, REC | rec yds 10–50 by 5, then by 10 to 150; receptions 1–11 |
| TD | ANY TD | 1, 2, 3 (rushing + receiving TDs) |

Each player gets only part of a ladder. Fantasy points, longest reception and first-TD markets are
out of scope.

## The streak rule

A leg qualifies when the player has hit that line in at least **8 consecutive games played**, at
least **4 of them this season** (both adjustable in Filters), and the best ask is **95¢ or less**.

- History comes from Statz's team game-by-game grid: his team's **last 15 games**, regular season
  and playoffs, **across the season boundary**. Games he didn't play don't break or extend a streak;
  a game he played with nothing recorded counts as 0.
- The "this season" minimum stops last year's role from qualifying on its own. It empties the
  board for the first 3–4 weeks of a season unless lowered.
- A backtest on 2024–25 nflverse data chose 8/4 over 6/3 and 10/5: highest-qualifying-rung legs hit
  about 87.5% of the time, close to the average p_adj of those legs.

## Board columns

| Column | Meaning |
|---|---|
| Player, Team vs Opp, kickoff | Team colour stripe; the player and his game |
| Leg | The stat and line: player records **at least** `Line` (e.g. REC YDS 30+). `SAFER` label when the Safer box is ticked and the leg qualifies |
| Injury | Statz injury report: Healthy (not listed), Questionable, Doubtful, Out, or a reserve list (IR, PUP, NFI). Out players are dimmed and moved to the bottom |
| Flag | One icon per leg, coloured by its most serious flag: **red** injury-listed, **orange** Statz projection below the line (alone or with usage), **yellow** usage dropping only, **grey** only other flags (short week, blowout risk, team mismatch, thin book) or flags that can't be computed. No icon = no flags. Click it for a plain-words explanation of each flag with its numbers |
| Ask | YES best ask on Polymarket US (the max-price filter uses this) |
| Edge adj (pp) | p_adj − (price + fee), in percentage points, where price is the order-book fill for your stake once read, else the event's ask. Colour deepens with size (green above 0, red below); hover it to see which price was used. Default ranking |
| Streak | Consecutive most recent games played at or above the line, with how many are this season. "15+" = every game in the 15-game window hit |
| Last 10 | Last 10 games played: green H = at or above the line, red M = below (oldest left); a thin bar marks the season break |
| H/G | Games at or above the line / games played in the window |
| Comfort | 0–100: average margin over the streak in standard deviations, 100·min(avg/std, 2)/2. Display only |

**Safer** (Filters): highlights legs whose ask + edge (adj)/100 is 0.88 or higher, roughly
p_adj minus the fee. Display only; nothing is hidden.

Click a row for the **leg detail** page:

| Item | Meaning |
|---|---|
| Price (YES), marked BOOK or EVENT | Event best ask, bid, fill for the stake, fee, cost (price + fee), spread, contracts your stake buys, and a warning if the book is thin, empty or couldn't be read |
| Flags | The same explanations as the flag icon, or "No flags" |
| Order depth | Live YES order book: contracts offered at each ask, and bids |
| Stat minus the line | Bars of (stat − line) per game played: green at or above the line, red below |
| Leg numbers | p adj, p raw (hit rate over the active streak, so 100% for every streak leg), raw edge, streak, hits / games, games missed in the window, comfort, near misses, min / avg margin, std, usage (last 3 games' attempts / carries / targets vs his window average), Statz projection and its distance from the line, how his name was matched |
| Near misses | Streak games within 5 yds (pass yds 10), 1 for counts, exactly on the line for TDs and INTs |
| If he doesn't play | No snap of any kind → settles at the last fair market price (≈ refund at the pre-news price) |
| Games played | Every game in the window: date, season, the stat, usage, hit or miss |
| Market rules | Polymarket's rules text for this market |
| ☆ Log pick | Saves the leg as it is now (price and fee, p, edges, streak, flags, injury) to the pick log. Refused once the game has kicked off |

Optional filters (Filters panel, off by default, each hides only legs whose flag is definitely on):
usage dropping (last 3 < 0.75 × window average), short week (≤ 4 days since the team's last game),
blowout risk (a side ≥ 80% to win), projection below the line (line + 10 yds, + 1 for counts, + 0
for TDs), injury-listed (statuses you choose).

**Results tab:** logged picks settle automatically on page load and on Refresh, for games that
have kicked off:

1. **Polymarket's own result** first (one event call per game): YES settled at 1 = hit, 0 = miss,
   any other price = void at that price (he took no snap, or the game moved).
2. **Until Polymarket resolves:** Statz's team grid once it has the game. A figure settles hit or
   miss. A blank stays pending ("did he play?"), because one special-teams snap counts as playing
   on Polymarket; it is never guessed as a void. Polymarket's result replaces a Statz one once it
   resolves.
3. **By hand:** Hit / Miss / Void buttons on pending picks.

It shows the record, hit rate, staked, P&L and P&L per $1 (one contract per pick; voids left out of
hit rate, P&L per $1 and calibration), calibration by p_adj and p_raw (<80, 80–85, 85–90, 90–95,
95–100 %), and every pick with how it was settled. The log is `data/picks.csv` (gitignored).

**Skipped tab:** props with no Statz player match, Polymarket markets that couldn't be used (a
started game is one line), games that failed to load, and any Statz call that failed.

## Known limitations

- **Edge is only as good as p.** p_adj is a simple shrinkage of the window hit rate,
  (h + k·m′)/(n + k) with m′ = min(0.80, h/n) and k = 10. It ignores opponent, weather and role
  changes. Judge it on the Results tab's calibration table after 50–100 settled picks, not before.
- **History is the team's last 15 games** (Statz's limit), so "15+" streaks may be longer.
- **Players with fewer than 5 of their team's last 15 games** are left out of Statz's grids: they
  match through Statz search but have no history, so they never qualify.
- **ANY TD history counts rushing and receiving TDs only.** Polymarket also counts return and
  fumble-recovery TDs, so those are misses in the history but hits on Polymarket.
- **Projections exist only for Statz's current week**, so legs of a later week show `projection?`.
- **Loading is slow by design:** Polymarket allows about one request per 2 s, so a full week takes
  about a minute and each order book about 2 s. Crossing into another week reloads it.
- **Prices are a snapshot** from the refresh; the detail page says if the ask has moved since.
- **Settlement can lag:** a pick stays pending until Polymarket resolves (usually within about half
  an hour of 11:59 PM ET on game day) or Statz has the game. What Polymarket returns for a void
  hasn't been seen yet.
- **Local, single-user only.** The pick log is one CSV file and there is no login. Hosting it for
  several people would need per-user accounts, a database for picks, scheduled cached refreshes
  instead of one fetch per visitor, and Statz's permission.

## Docs

`docs/SPEC.md` (what and how), `docs/DATA_SOURCES.md` (verified facts about both sources),
`CLAUDE.md` (project rules).

## License

MIT. See `LICENSE`.
