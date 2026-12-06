// The page, ported from the NBA app's web/src/App.tsx with plain styling. NFL: a week picker and day
// filter instead of a date, and progressive loading: the board fills in game by game while order books
// are read in the background; the page polls until both are done.
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type BoardSummary, type Config, type Leg, type LegsResponse, type Params } from './api'
import { BoardTable, Featured, FilterPanel, Games } from './board'
import { LegDetailView } from './detail'
import { etTime } from './format'
import { ResultsTab, SkippedTab } from './results'
import { Banner, Button, Card, Chip, Pills, Progress, Tabs, ToggleChips } from './ui'

type Tab = 'board' | 'results' | 'skipped'
const POLL_MS = 1500

export default function App() {
  const [cfg, setCfg] = useState<Config | null>(null)
  const [p, setP] = useState<Params | null>(null)
  const [board, setBoard] = useState<BoardSummary | null>(null)
  const [legs, setLegs] = useState<LegsResponse | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [apiError, setApiError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('board')
  const [open, setOpen] = useState<Leg | null>(null)
  const boardSeq = useRef(0)  // only the newest refresh may land
  const pollSeq = useRef(0)

  const refresh = useCallback((week: number | null) => {
    const mine = ++boardSeq.current
    setRefreshing(true)
    setLegs(null)
    setOpen(null)
    setP((old) => (old ? { ...old, game: null } : old))
    api.newBoard(week)
      .then((b) => { if (mine === boardSeq.current) { setBoard(b); setApiError(null) } })
      .catch((e) => { if (mine === boardSeq.current) setApiError(String(e)) })
      .finally(() => { if (mine === boardSeq.current) setRefreshing(false) })
  }, [])

  // Page load: config, then the default week (Statz's upcoming week).
  useEffect(() => {
    api.config().then((c) => { setCfg(c); setP(c.defaults) }).catch((e) => setApiError(String(e)))
    refresh(null)
  }, [refresh])

  // Poll the board summary and the legs while games load and books are read; re-scores (never refetches)
  // whenever a filter changes.
  const boardId = board?.id
  useEffect(() => {
    if (!boardId || !p) return
    const mine = ++pollSeq.current
    let t: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const [s, l] = await Promise.all([api.summary(boardId), api.legs(boardId, p)])
        if (mine !== pollSeq.current) return
        setBoard(s)
        setLegs(l)
        if (!s.done || l.loading || (l.pricing.pending ?? 0) > 0) t = setTimeout(poll, POLL_MS)
      } catch (e) {
        if (mine === pollSeq.current) setApiError(String(e))
      }
    }
    t = setTimeout(poll, 100)
    return () => clearTimeout(t)
  }, [boardId, p])

  const set = (patch: Partial<Params>) => setP((old) => (old ? { ...old, ...patch } : old))

  if (!cfg || !p) {
    return <Shell><Card className="p-6 text-center text-gray-700">{apiError ? <span className="text-red-800">API unreachable: {apiError}</span> : 'Loading…'}</Card></Shell>
  }

  const failed = board ? Object.entries(board.sources).filter(([, e]) => e) : []
  const loadedGames = board?.games.filter((g) => g.status === 'loaded').length ?? 0
  const loadingGames = board?.games.filter((g) => g.status === 'queued' || g.status === 'loading').length ?? 0
  const pending = legs?.pricing.pending ?? 0
  const progress = !board ? 'Starting…'
    : !board.done ? `Loading games: ${loadedGames} loaded, ${loadingGames} to go`
    : pending > 0 ? `Reading order books: ${legs?.pricing.done ?? 0} of ${legs?.pricing.total ?? 0} legs book-priced`
    : null
  const featuredNote = failed.length ? 'No legs: a source failed (see above).'
    : progress ? 'Picked once games and order books are done.'
    : 'No positive-edge leg with a book price this week.'

  return (
    <Shell>
      <Card className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div>
          <h1 className="text-lg font-bold">NFL Safe Parlay Indicator</h1>
          <p className="text-sm text-gray-600">NFL player props on Polymarket US · {board?.week ? `week ${board.week}` : 'loading week…'} · research only, single legs</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {board && Object.entries(board.sources).map(([name, err]) => {
            const partial = name === 'Statz' && !err && Object.keys(board.statz_errors).length > 0
            return <Chip key={name} tone={err ? 'bad' : partial ? 'warn' : 'good'}>{err ? '✗' : partial ? '⚠' : '✓'} {name}{partial ? `: ${Object.keys(board.statz_errors).length} failed calls` : ''}</Chip>
          })}
          {board && <span className="text-sm text-gray-600">refreshed {etTime(board.fetched_at)} ET</span>}
          <label className="flex items-center gap-1 text-sm">
            Week
            <input type="number" min={1} max={22} value={board?.week ?? ''} aria-label="NFL week"
              onChange={(e) => { const w = Number(e.target.value); if (w >= 1 && w <= 22) refresh(w) }}
              className="w-14 rounded border border-gray-300 px-1 py-0.5 text-right" />
          </label>
          <Button primary onClick={() => refresh(board?.week ?? null)} disabled={refreshing}>{refreshing ? 'Refreshing…' : '↻ Refresh'}</Button>
        </div>
      </Card>

      {apiError && <Banner tone="bad">API error: {apiError}</Banner>}
      {failed.map(([name, err]) => <Banner key={name} tone="bad"><b>{name} failed:</b> {err}</Banner>)}

      {open && board ? (
        <LegDetailView boardId={board.id} slug={open.market_slug} p={p} onBack={() => setOpen(null)} />
      ) : (
        <div className="grid gap-3 lg:grid-cols-[300px_minmax(0,1fr)]">
          <div className="space-y-3">
            <Featured leg={legs?.featured ?? null} stake={p.stake} onOpen={setOpen} note={featuredNote} />
            <Games games={board?.games ?? []} known={board?.games_known ?? false} selected={p.game} onSelect={(g) => set({ game: g })} />
          </div>

          <Card className="min-w-0">
            <Tabs<Tab> value={tab} onChange={setTab} tabs={[
              { id: 'board', label: 'Board' },
              { id: 'results', label: 'Results' },
              { id: 'skipped', label: `Skipped${board ? ` (${board.skipped_count + board.unmatched.length})` : ''}` },
            ]} />
            {tab === 'board' && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 px-3 pt-3">
                  <Pills value={p.group} onChange={(v) => set({ group: v })}
                    options={[{ id: 'All', label: 'All' }, ...Object.keys(cfg.groups).map((g) => ({ id: g, label: g }))]} />
                  <div className="flex items-center gap-2 text-sm">
                    <span className="text-gray-700">Days</span>
                    <ToggleChips options={cfg.days.map((d) => ({ id: d, label: d }))} selected={p.days} onChange={(v) => set({ days: v })} />
                  </div>
                </div>
                <FilterPanel p={p} set={set} cfg={cfg} />
                <div className="flex flex-wrap items-baseline justify-between gap-2 px-3 pb-1 pt-3">
                  <h3 className="font-semibold">
                    {legs ? `${legs.legs.length} leg${legs.legs.length === 1 ? '' : 's'}` : 'Legs'}
                    {legs && <span className="ml-2 text-sm font-normal text-gray-600">of {legs.total_matched} matched props{p.game ? ' · one game' : ''}</span>}
                  </h3>
                  {progress ? <Progress>{progress}</Progress>
                    : <span className="text-xs text-gray-600">edge = p − (price + fee) · <b>book</b> = fill for ${p.stake} from the order book, <b>event</b> = event best ask · click a row</span>}
                </div>
                {!legs ? <p className="p-6 text-center text-gray-600"><Progress>{progress ?? 'Loading…'}</Progress></p>
                  : legs.legs.length ? <BoardTable legs={legs.legs} rankBy={p.rank_by} onOpen={setOpen} />
                  : <p className="p-6 text-center text-gray-600">{failed.length ? 'No legs: a source failed (see above).'
                      : !board?.done ? 'No legs pass the filters yet; more games are loading.'
                      : 'No legs pass the current filters.'}</p>}
              </>
            )}
            {tab === 'results' && <ResultsTab />}
            {tab === 'skipped' && <SkippedTab board={board} />}
          </Card>
        </div>
      )}
    </Shell>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-[1400px] space-y-3 p-3 text-gray-900">{children}</div>
}
