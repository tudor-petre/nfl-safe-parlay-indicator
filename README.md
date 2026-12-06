# NFL Safe Parlay Indicator

A personal research tool for NFL player props on **Polymarket US**. It finds props where the
player has hit that exact line in a long run of recent games, then ranks those single legs by
**edge**: estimated probability minus what the leg really costs (best ask + taker fee).

It never places orders, never needs a key and never builds or suggests combos. You pick the legs;
the app can check a combo you are about to place and keep a log of the combos you placed.

> **Research tool, not betting advice.** Streaks are not guarantees, and the edge estimate is
> unvalidated until enough logged legs have settled (see the Results tab). Polymarket US is
> available only in some locations and to users above a minimum age; check that you're allowed to
> use it before trading anything you see here.

## Setup, step by step

This guide assumes you have never used a terminal. It takes about 15 minutes the first time.
Every step says what to type, what you should see, and what to do if it goes wrong. Follow the
**Mac** or the **Windows** lines; lines without a label are for both.

You will install two free tools, download the app, and start it:

- **uv**: runs the Python part of the app. It also downloads the right Python for you.
- **Node.js**: builds the web page you'll look at.

Nothing here needs an account, a key or a credit card.

### Terminal basics (read this first)

The **terminal** is a window where you type commands instead of clicking. A **command** is one
line of text that you type (or paste) and then press **Enter** to run.

**Open the terminal**

- **Mac:**
  1. Press **Cmd + Space**. A search bar opens.
  2. Type `Terminal`.
  3. Press **Enter**. A window opens with a line ending in `%` and a blinking cursor.
- **Windows:**
  1. Click the **Start** button.
  2. Type `PowerShell`.
  3. Click **Windows PowerShell**. A blue or black window opens with a line like `PS C:\Users\you>`.

**Paste a command**

The safest way is to copy each command from this page and paste it.

- **Mac:** copy with **Cmd + C**, paste in the terminal with **Cmd + V**.
- **Windows:** copy with **Ctrl + C**, paste in the terminal with **Ctrl + V** (or right-click
  inside the window). Don't press Ctrl + C *in the terminal* to copy: there it stops whatever is
  running.

After pasting, press **Enter** to run the command.

**Tell whether a command has finished**

- **Still running:** text may keep appearing, or nothing happens yet, and there's no new prompt
  line. Wait.
- **Finished:** a fresh prompt line appears at the bottom (ending in `%` on Mac, `>` on Windows)
  with the cursor after it. You can type the next command.
- **Stop a command:** press **Ctrl + C** (on Mac too, it's Ctrl, not Cmd).

**Passwords**

If the terminal asks for your password, type your computer's login password and press Enter.
**Nothing appears while you type**, not even dots. That's normal: it is still typing. The steps
below shouldn't need it, but some installers ask.

**Pop-ups**

- **Mac:** "“Terminal” would like to access files in your Downloads folder": click **Allow**.
- **Mac:** "… can't be opened because it is from an unidentified developer": open **System
  Settings → Privacy & Security**, scroll down, click **Open Anyway** next to the blocked app, then
  try again. Only do this for files you downloaded from the links in this guide.
- **Windows:** "Windows protected your PC": click **More info**, then **Run anyway**. Again, only
  for the installers linked here.

### Step 1: Install uv

1. Open the terminal (see above).
2. Copy the line for your computer and paste it into the terminal:
   - **Mac:**
     ```
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
   - **Windows:**
     ```
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
3. Press **Enter**.
4. **While it runs:** a few lines about downloading and installing appear. It takes under a minute.
5. **When it worked:** the last lines say `everything's installed!` and a new prompt line appears.
6. **Close the terminal window and open a new one.** The new window is the one that knows about uv.
7. Type this and press Enter:
   ```
   uv --version
   ```
8. **When it worked:** you see one line like `uv 0.9.5`. Any number is fine.

**If it didn't work:**

- `command not found: uv` (Mac) or `uv is not recognized` (Windows): you're probably still in the
  old window. Close every terminal window, open a new one, and try step 7 again.
- `curl: command not found` or a network error: check your internet connection and paste step 2
  again.
- Still stuck: restart the computer, then repeat from step 7.

### Step 2: Install Node.js

1. In your web browser, go to **https://nodejs.org**.
2. Click the big **Download** button for the **LTS** version. The number must be **22 or higher**.
3. Open the file you downloaded. It is in your **Downloads** folder (see Step 3 for how to find
   it). On Mac it ends in `.pkg`, on Windows in `.msi`.
4. Click **Continue** / **Next** on each screen and **Agree** to the license.
   - **Mac:** it asks for your Mac password in a pop-up box. Type it and click **Install
     Software**.
   - **Windows:** on the screen "Tools for Native Modules", **leave the box unchecked**. Click
     **Next**, then **Install**, and **Yes** when Windows asks to allow changes.
5. **When it worked:** the installer says the installation was successful. Click **Close**.
6. **Close every terminal window and open a new one.**
7. Type this and press Enter:
   ```
   node --version
   ```
8. **When it worked:** you see a version like `v22.23.5` or higher (`v24…` is fine too).

**If it didn't work:**

- `command not found: node` or `node is not recognized`: close all terminal windows, open a new one
  and try step 7 again. If it still fails, restart the computer and try again.
- The version starts with `v20` or lower: download the newer LTS from nodejs.org and install it over
  the old one.

### Step 3: Download the app

1. In your browser, go to **https://github.com/tudor-petre/nfl-safe-parlay-indicator**.
2. Click the green **Code** button.
3. Click **Download ZIP**. A ZIP is a compressed folder.
4. Find it in your **Downloads** folder:
   - **Mac:** open **Finder** (the blue face in the Dock) and click **Downloads** in the left side
     bar. Safari usually unzips it for you into a folder named **nfl-safe-parlay-indicator-main**.
     If you only see `nfl-safe-parlay-indicator-main.zip`, double-click it to unzip.
   - **Windows:** open **File Explorer** (the yellow folder on the taskbar) and click
     **Downloads**. Right-click `nfl-safe-parlay-indicator-main.zip` and choose **Extract All…**.
     In the box that opens, **delete the last part of the path so it ends in `\Downloads`**, then
     click **Extract**. (If you skip that, you'll get a folder inside a folder; Step 4 shows how
     to handle it.)
5. **When it worked:** your Downloads folder has a folder named **nfl-safe-parlay-indicator-main**
   with files like `api.py` and `README.md` inside.

**If it didn't work:**

- No ZIP in Downloads: your browser may save elsewhere. Look in the browser's downloads list (Mac
  Safari: the down-arrow button at the top right; Chrome: the down-arrow at the top right) and click
  the file's folder icon.
- "Extract All" is missing on Windows: right-click the ZIP, choose **Open with → Windows
  Explorer**, then **Extract all** at the top.

### Step 4: Point the terminal at the app's folder

The terminal always works "inside" one folder. This step moves it into the app's folder.

1. Open a terminal (or use the one from Step 2).
2. Type the line for your computer and press Enter:
   - **Mac:**
     ```
     cd ~/Downloads/nfl-safe-parlay-indicator-main
     ```
   - **Windows:**
     ```
     cd $HOME\Downloads\nfl-safe-parlay-indicator-main
     ```
3. **When it worked:** nothing much is printed, but the prompt now ends in
   `nfl-safe-parlay-indicator-main`.
4. Check you're in the right place. Type this and press Enter:
   ```
   ls
   ```
5. **When it worked:** the list includes `api.py`, `README.md` and a folder `web`.

**If it didn't work:**

- `no such file or directory` / `Cannot find path`: the folder isn't where the command looked.
  Check Step 3, point 5, and make sure the name matches exactly.
- The `ls` list shows only another `nfl-safe-parlay-indicator-main` (Windows folder inside a
  folder): type `cd nfl-safe-parlay-indicator-main`, press Enter, and run `ls` again.

### Step 5: Start the app

1. In the same terminal (inside the app's folder), type this and press Enter:
   ```
   uv run python api.py
   ```
2. **While it runs the first time (2–4 minutes):** lots of text scrolls past. uv downloads Python
   and the app's parts (`Downloading cpython-3.12…`, `Installed … packages`), then Node builds the
   web page (`added … packages`, then `✓ built in …`). Wait.
3. **When it worked:** you see these two lines and the text stops:
   ```
   NFL Safe Parlay Indicator on http://localhost:8000
   INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
   ```
4. **Leave this terminal window open.** This command doesn't "finish": it keeps the app running
   until you stop it. New lines appear in it while you use the app; that's normal.

**If it didn't work:**

- `npm not found: install Node.js…`: go back to Step 2, then open a new terminal and repeat Step 4
  and this step.
- `command not found: uv` / `uv is not recognized`: go back to Step 1, point 6.
- `address already in use` / `error while attempting to bind on address`: the app (or something
  else) is already running on port 8000. Close any other terminal window that runs the app and try
  again. Or start it on another port and use that number in Step 6:
  - **Mac:** `PORT=8001 uv run python api.py`
  - **Windows:** `$env:PORT=8001; uv run python api.py`
- Red text ending in an error during the first start: check your internet connection and run the
  same command again. It continues where it stopped.

### Step 6: Open it in your browser

1. In your browser's address bar, type `localhost:8000` and press **Enter**.
2. **When it worked:** a dark page titled **NFL Safe Parlay Indicator** appears. See the next
   section for what happens then.

**If it didn't work:** "This site can't be reached" means the app isn't running. Look at the
terminal from Step 5: if you see a prompt line instead of the two "running" lines, start it again
with Step 5.

### Stopping, and starting again later

- **Stop the app:** click the terminal window that runs it and press **Ctrl + C**. A prompt line
  comes back. Closing that terminal window also stops it.
- **Start it again another day:** open a terminal, do **Step 4** (the `cd` line), then **Step 5**.
  Later starts take a few seconds, not minutes.
- **Get a newer version:** download the ZIP again (Step 3), replacing the old folder. Your logged
  combos live in the folder's `data` subfolder: copy `data/combos.csv`, `data/combo_legs.csv` (and
  the old `data/picks.csv`, if you have one) into the new folder first if you want to keep them.

If you already use git: `git clone https://github.com/tudor-petre/nfl-safe-parlay-indicator.git`,
`cd nfl-safe-parlay-indicator`, then Step 5.

## Your first time using the app

A few words used below:

- **Prop** or **leg**: one bet on one player, like "Ezra Hale gets 30 or more receiving yards".
  (Ezra Hale is a made-up player used in the examples here.)
- **Ask**: the lowest price someone will sell YES at on Polymarket US, in dollars. 0.71 means a
  contract that pays $1 if it happens costs 71¢.
- **Edge**: how much better the leg looks than its price, in percentage points. +10 means the app
  thinks it's 10 points more likely than the price says. It's an estimate, not a promise.

**What loads first (about 1 minute)**

1. The page opens on the **next game day**, for example **Sunday, December 6**, shown in the Games
   card on the left.
2. Games load one at a time, earliest kickoff first. Each game in the Games card shows `queued`,
   then `loading…`, then how many props it has. At the top of the table you see
   `Loading games: 4 of 12 loaded`.
3. The first legs appear after a few seconds, and more arrive as each game loads. A full week takes
   about a minute.
4. When every game has loaded, the **Featured** card (top left) shows the best leg of the day.

**Read one leg**

Take a row like this one:

| # | Player | Leg | Injury | Flag | Ask | Edge adj | Streak | Last 10 | H/G | Comfort |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 | Ezra Hale, HOU vs PIT · 8:20 PM | REC YDS 30+ | Healthy | | 0.71 | +15.8 | 10+ (10 this yr) | 10 green H | 10/10 | 68 |

- **Leg:** he needs **30 or more receiving yards** for YES to win.
- **Injury:** he isn't on the injury report.
- **Ask 0.71:** a YES contract costs 71¢ (plus a small fee).
- **Edge adj +15.8:** the app's estimate is about 16 points better than the price. Bigger and
  greener is better; red means the price looks too high.
- **Streak 10+ (10 this yr):** he reached 30 yards in every one of his last 10 games, all this
  season. The `+` means every game the app can see hit, so the streak may be longer.
- **Last 10:** green **H** = hit, red **M** = miss, oldest on the left.
- **H/G 10/10:** hits out of games played in his team's last 15 games.
- **Comfort 68:** how far above the line he usually lands (0 = just scraping by, 100 = far above).

**What the flag colours mean**

The **Flag** column shows at most one flag per leg, in its most serious colour. Click it to read
exactly why, with the numbers.

- **Red:** he is on the injury report (Questionable, Doubtful, Out, or a reserve list).
- **Orange:** Statz projects him below the line for this game.
- **Yellow:** his recent playing time is dropping (fewer targets, carries or passes than usual).
- **Grey:** something smaller, like a short week, a likely blowout, or a check that couldn't run.
- **No flag:** nothing to warn about.

Ticking **Safer** in the Filters panel adds a blue "SAFER" label to legs where ask + edge/100 is
0.88 or more.

**Open a leg**

1. Click anywhere on the row (not on the flag).
2. The leg page shows the price box (best ask, bid, fee, cost), the flag explanations, the order
   book, a chart of each game against the line, all the numbers, and the market's rules.
3. Click **← Board** to go back.

**Check a combo, then log it once placed**

1. Tick the box at the left of each leg you want in the combo. The **Combo checker** card (left)
   lists them. **+ Add a manual leg** adds a leg that isn't on the board: type the player, stat, line
   and game day; the app looks him up in Statz and on Polymarket US (about 2 s).
2. Type the multiplier Polymarket US quotes you. The card shows **P(all hit)** (the product of each
   leg's p adj), the **fair multiplier** (1 / P) and **EV per $1** (P × multiplier − 1).
3. When legs share a game, the numbers get a `≈` and a **rough** note: in the NFL a QB and his
   receivers (and both offenses in a shootout) move together, so the product can be well off. Two
   legs on the same player get their own note.
4. After placing the combo on Polymarket US yourself, click **Log as placed**, enter what it cost
   and the multiplier you got, then **Log N-leg combo**. A green line says, for example,
   `Logged a 3-leg combo: $10.00 at 2.4x`. Logging doesn't place a bet.

**Check Results the next day**

1. Start the app again (Step 4 and Step 5 above) and open `localhost:8000`.
2. Click the **Results** tab. The app settles finished games every time the page opens (and on
   **Refresh**), using Polymarket's official result, or Statz's stats until Polymarket has one.
3. Each pick shows **hit**, **miss**, **void** (he didn't play) or **pending**. Polymarket usually
   settles within about half an hour after midnight Eastern time on game day.
4. Still **pending** with "did he play?" means Statz has no stats for him in that game. Check the
   game yourself, then click **hit**, **miss** or **void** on that row.
5. The boxes at the top show your record, hit rate and profit; the calibration tables compare the
   app's estimates with what really happened.

## Data sources (no accounts or keys)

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

- Tests: `uv run pytest` (136 tests, no network needed).

- Frontend work: `uv run python api.py --no-build` in one shell and `npm --prefix web run dev` in
  another (Vite proxies `/api`).
- After editing Python code (`api.py`, `src/nfl_spi/`), restart the server.
- Test fixtures in `tests/fixtures/` are used only by the tests: trimmed real Polymarket responses,
  and **synthetic** Statz responses (real shape, invented names and numbers). The app never reads
  them; it always fetches live data.
- Statz team grids are cached in `data/statz_cache/` (gitignored), keyed by team, stat and the
  team's last game, so a grid is fetched again only after that team plays.
- `NFL_SPI_COMBOS_DIR=/tmp/x` puts `combos.csv` and `combo_legs.csv` somewhere else, and
  `NFL_SPI_PICKS_PATH=/tmp/x.csv` the old single-pick log.

### When data is fetched

- On page open and on **Refresh**: the app loads one NFL week (Statz's upcoming week by default),
  one game at a time in kickoff order, and the board fills in as each game arrives. Measured on
  week 13: first legs after about 6 s, all 13 games in about 55 s. A Refresh stops the previous
  refresh's loading straight away.
- Legs are priced and ranked at the event's best ask. The order book is read only for a leg you
  open (about 2 s), for its order depth.
- Filters and Advanced settings re-score the same fetch; they never refetch.
- The board shows **one game day** at a time: the next day with a game not yet kicked off. The ←
  → arrows in the Games card move between game days, never before today; → past the week's last
  game day loads the next week. Polymarket lists props about 4 days before kickoff; a day with
  none yet says so.

## Layout

- **Featured** (left, top): the best leg of the shown game day by edge with current filters. Never
  an Out player, and only a leg with a positive edge. Shown once the week's games have loaded.
- **Combo checker** (left): the legs you ticked or added, the quoted multiplier, P(all hit), fair
  multiplier, EV per $1, and **Log as placed**.
- **Games** (left): "← Sunday, December 6 →", then each game's kickoff, load status, teams with
  their colour accent, Statz projected points and win chance. Click a loaded game to show only its
  legs.
- **Board / Results / Skipped** tabs (right). Board has the All / PASS / RUSH / REC / TD pill, a
  collapsible Filters panel (min streak, min this season, max price, ranking, stats, flags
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
| ☐ | Tick to add the leg to the combo checker |
| Player, Team vs Opp, kickoff | Team colour stripe; the player and his game |
| Leg | The stat and line: player records **at least** `Line` (e.g. REC YDS 30+). `SAFER` label when the Safer box is ticked and the leg qualifies |
| Injury | Statz injury report: Healthy (not listed), Questionable, Doubtful, Out, or a reserve list (IR, PUP, NFI). Out players are dimmed and moved to the bottom |
| Flag | One icon per leg, coloured by its most serious flag: **red** injury-listed, **orange** Statz projection below the line (alone or with usage), **yellow** usage dropping only, **grey** only other flags (short week, blowout risk, team mismatch) or flags that can't be computed. No icon = no flags. Click it for a plain-words explanation of each flag with its numbers |
| Ask | YES best ask on Polymarket US (the max-price filter uses this) |
| Edge adj (pp) | p_adj − (best ask + fee), in percentage points. Colour deepens with size (green above 0, red below); hover it for the ask, fee and cost. Default ranking |
| Streak | Consecutive most recent games played at or above the line, with how many are this season. "15+" = every game in the 15-game window hit |
| Last 10 | Last 10 games played: green H = at or above the line, red M = below (oldest left); a thin bar marks the season break |
| H/G | Games at or above the line / games played in the window |
| Comfort | 0–100: average margin over the streak in standard deviations, 100·min(avg/std, 2)/2. Display only |

**Safer** (Filters): highlights legs whose ask + edge (adj)/100 is 0.88 or higher, roughly
p_adj minus the fee. Display only; nothing is hidden.

Click a row for the **leg detail** page:

| Item | Meaning |
|---|---|
| Price (YES) | Best ask, bid, fee, cost (best ask + fee), spread |
| Flags | The same explanations as the flag icon, or "No flags" |
| Order depth | Live YES order book: contracts offered at each ask, and bids |
| Stat minus the line | Bars of (stat − line) per game played: green at or above the line, red below |
| Leg numbers | p adj, p raw (hit rate over the active streak, so 100% for every streak leg), raw edge, streak, hits / games, games missed in the window, comfort, near misses, min / avg margin, std, usage (last 3 games' attempts / carries / targets vs his window average), Statz projection and its distance from the line, how his name was matched |
| Near misses | Streak games within 5 yds (pass yds 10), 1 for counts, exactly on the line for TDs and INTs |
| If he doesn't play | No snap of any kind → settles at the last fair market price (≈ refund at the pre-news price) |
| Games played | Every game in the window: date, season, the stat, usage, hit or miss |
| Market rules | Polymarket's rules text for this market |

Optional filters (Filters panel, off by default, each hides only legs whose flag is definitely on):
usage dropping (last 3 < 0.75 × window average), short week (≤ 4 days since the team's last game),
blowout risk (a side ≥ 80% to win), projection below the line (line + 10 yds, + 1 for counts, + 0
for TDs), injury-listed (statuses you choose).

**Results tab:** logged combo legs (and old single picks) settle automatically on page load and on
Refresh, for games that have kicked off:

1. **Polymarket's own result** first (one event call per game): YES settled at 1 = hit, 0 = miss,
   any other price = void at that price (he took no snap, or the game moved).
2. **Until Polymarket resolves:** Statz's team grid once it has the game. A figure settles hit or
   miss. A blank stays pending ("did he play?"), because one special-teams snap counts as playing
   on Polymarket; it is never guessed as a void. Polymarket's result replaces a Statz one once it
   resolves.
3. **By hand:** Hit / Miss / Void buttons on a pending leg whose game has kicked off.

A combo is **won** when every leg hits (payout = cost × multiplier), **lost** on any miss. A void leg
(no snap, or the game postponed more than 48 h) pays its last fair market price: the combo then
**needs review** until you confirm that price (the market's own price is offered; check it first).

It shows the combo record, cost, payout, P&L and ROI; each combo with its legs, the multiplier you
got vs the fair one, and the game day it still waits on; Edit (cost, multiplier, note, add or remove a
leg) and Delete; leg calibration by p_adj and p_raw (<80, 80–85, 85–90, 90–95, 95–100 %) over combo
legs and old single picks (All / Combo legs / Single picks); and the old single picks as history. The
logs are `data/combos.csv` and `data/combo_legs.csv` (gitignored).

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
  about a minute, a leg's order depth about 2 s, and a manual leg's lookup about 2 s. Crossing into another week reloads it.
- **Prices are a snapshot** from the refresh; the detail page says if the ask has moved since.
- **No size at the best ask:** the event listing gives none, so a tiny ask (a few cents' worth) shows
  as the price; open the leg to see the order depth.
- **The combo checker treats legs as independent.** Same-game legs are marked rough, but the app
  doesn't model the correlation.
- **Settlement can lag:** a leg stays pending until Polymarket resolves (usually within about half
  an hour of 11:59 PM ET on game day) or Statz has the game. What Polymarket returns for a void
  hasn't been seen yet.
- **Local, single-user only.** The combo log is two CSV files and there is no login. Hosting it for
  several people would need per-user accounts, a database for picks, scheduled cached refreshes
  instead of one fetch per visitor, and Statz's permission.

## Docs

`docs/SPEC.md` (what and how), `docs/DATA_SOURCES.md` (verified facts about both sources),
`CLAUDE.md` (project rules).

## License

MIT. See `LICENSE`.
