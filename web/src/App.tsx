// The page, ported from the NBA app's web/src/App.tsx. Dark theme, ESPN-like layout. The board loads one
// NFL week game by game (nearest kickoff first) and shows one game day at a time: the next upcoming one
// by default, ← → between game days (never before today), crossing into the next / previous week at the
// ends. The page polls until the games are loaded. Ticked legs feed the combo checker (only those legs).
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type BoardSummary, type Config, type Leg, type LegsResponse, type Params, type Picked } from './api'
import { BoardTable, Featured, FilterPanel, Games } from './board'
import { ComboPanel } from './combo'
import { LegDetailView } from './detail'
import { etDate, etTime, longDate, todayET } from './format'
import { ResultsTab, SkippedTab } from './results'
import { Banner, Button, Card, Chip, Pills, Progress, Tabs } from './ui'

type Tab = 'board' | 'results' | 'skipped'
type Want = 'first' | 'last' | 'keep' | null  // which game day to show once a refresh's schedule is known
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
  const [safer, setSafer] = useState(false)
  const [picked, setPicked] = useState<Picked[]>([])  // legs ticked or typed in, for the combo checker
  const [settled, setSettled] = useState<{ settled: number; errors: Record<string, string>; at: number } | null>(null)
  const boardSeq = useRef(0)  // only the newest refresh may land
  const pollSeq = useRef(0)
  const want = useRef<Want>(null)
  const startWeek = useRef<number | null>(null)  // the week loaded at page open: ← never goes before it

  const set = useCallback((patch: Partial<Params>) => setP((old) => (old ? { ...old, ...patch } : old)), [])

  const refresh = useCallback((week: number | null, w: Want = null) => {
    const mine = ++boardSeq.current
    want.current = w
    setRefreshing(true)
    setLegs(null)
    setOpen(null)
    setPicked((old) => old.filter((x) => x.ref.manual))  // a new refresh: board ticks belong to the old one
    api.newBoard(week)
      .then((b) => { if (mine === boardSeq.current) { setBoard(b); setApiError(null) } })
      .catch((e) => { if (mine === boardSeq.current) setApiError(String(e)) })
      .finally(() => { if (mine === boardSeq.current) setRefreshing(false) })
  }, [])

  // Settle combo legs (and old single picks) whose games have kicked off: Polymarket first, then Statz.
  const settle = useCallback(() => {
    api.settle().then((r) => setSettled({ ...r, at: Date.now() }))
      .catch((e) => setSettled({ settled: 0, errors: { API: String(e) }, at: Date.now() }))
  }, [])

  // Page load: config, Statz's upcoming week, and settlement.
  useEffect(() => {
    api.config().then((c) => { setCfg(c); setP({ ...c.defaults, date: null }) }).catch((e) => setApiError(String(e)))
    refresh(null)
    settle()
  }, [refresh, settle])

  // Game days of the loaded week, from today on (New York dates).
  const days = useMemo(() => {
    const today = todayET()
    return [...new Set((board?.games ?? []).filter((g) => g.kickoff).map((g) => etDate(g.kickoff!)))].filter((d) => d >= today).sort()
  }, [board?.games])
  const daysKey = days.join()

  // Pick the game day once a refresh's schedule is known: the requested end of the week, the same day
  // (Refresh), or the next day with a game not yet kicked off.
  useEffect(() => {
    if (!board?.games_known || !p) return
    if (startWeek.current == null && board.week != null) startWeek.current = board.week
    const w = want.current
    if (w === null && p.date && days.includes(p.date)) return
    const now = Date.now()
    const upcoming = days.find((d) => board.games.some((g) => g.kickoff && etDate(g.kickoff) === d && Date.parse(g.kickoff) > now))
    const next = w === 'first' ? days[0] : w === 'last' ? days.at(-1) : w === 'keep' && p.date && days.includes(p.date) ? p.date : upcoming ?? days[0]
    want.current = null
    if ((next ?? null) !== p.date) set({ date: next ?? null, game: null })
  }, [board?.id, board?.games_known, board?.week, daysKey]) // eslint-disable-line react-hooks/exhaustive-deps

  // Poll the summary (and, once a game day is picked, its legs) while games load.
  const boardId = board?.id
  useEffect(() => {
    if (!boardId || !p) return
    const mine = ++pollSeq.current
    let t: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const [s, l] = await Promise.all([api.summary(boardId), p.date ? api.legs(boardId, p) : Promise.resolve(null)])
        if (mine !== pollSeq.current) return
        setBoard(s)
        if (l) setLegs(l)
        if (!s.done || !p.date || (l && l.loading)) t = setTimeout(poll, POLL_MS)
      } catch (e) {
        if (mine === pollSeq.current) setApiError(String(e))
      }
    }
    t = setTimeout(poll, 100)
    return () => clearTimeout(t)
  }, [boardId, p])

  if (!cfg || !p) {
    return <Shell><Card className="p-6 text-center text-neutral-300">{apiError ? <span className="text-red-300">API unreachable: {apiError}</span> : 'Loading…'}</Card></Shell>
  }

  const idx = p.date ? days.indexOf(p.date) : -1
  const week = board?.week ?? null
  const laterWeek = week != null && startWeek.current != null && week > startWeek.current
  const prev = () => (idx > 0 ? set({ date: days[idx - 1], game: null }) : laterWeek && refresh(week - 1, 'last'))
  const next = () => (idx >= 0 && idx < days.length - 1 ? set({ date: days[idx + 1], game: null }) : week != null && refresh(week + 1, 'first'))
  const dayGames = (board?.games ?? []).filter((g) => g.kickoff && etDate(g.kickoff) === p.date)

  const failed = board ? Object.entries(board.sources).filter(([, e]) => e) : []
  const loaded = dayGames.filter((g) => g.status === 'loaded').length
  const waiting = dayGames.filter((g) => g.status === 'queued' || g.status === 'loading').length
  const progress = !board?.games_known ? 'Loading the schedule…'
    : waiting > 0 ? `Loading games: ${loaded} of ${loaded + waiting} loaded`
    : null
  const featuredNote = failed.length ? 'No legs: a source failed (see above).'
    : progress ? 'Picked once this day\'s games are loaded.'
    : 'No positive-edge leg on this day.'
  const tickKey = (l: Leg) => `${board?.id}:${l.market_slug}`
  const tick = (l: Leg) => {
    if (!board) return
    const key = tickKey(l)
    setPicked((old) => old.some((x) => x.key === key) ? old.filter((x) => x.key !== key)
      : [...old, { key, ref: { board_id: board.id, slug: l.market_slug }, leg: l }])
  }

  return (
    <Shell>
      <header className="flex flex-wrap items-end justify-between gap-3 rounded-lg border border-neutral-800 bg-neutral-900 px-5 py-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-neutral-50">NFL Safe Parlay Indicator</h1>
          <p className="mt-1 text-sm text-neutral-400">Player props on Polymarket US · {week ? `Week ${week}` : 'loading week…'}{p.date ? ` · ${longDate(p.date)}` : ''} · research only · ranks single legs, checks only the combos you pick</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {board && Object.entries(board.sources).map(([name, err]) => {
            const partial = name === 'Statz' && !err && Object.keys(board.statz_errors).length > 0
            return <Chip key={name} tone={err ? 'bad' : partial ? 'warn' : 'good'}>{err ? '✗' : partial ? '⚠' : '✓'} {name}{partial ? `: ${Object.keys(board.statz_errors).length} failed calls` : ''}</Chip>
          })}
          {board && <span className="text-sm text-neutral-400">refreshed {etTime(board.fetched_at)} ET</span>}
          <Button primary onClick={() => { refresh(week, 'keep'); settle() }} disabled={refreshing}>{refreshing ? 'Refreshing…' : '↻ Refresh'}</Button>
        </div>
      </header>

      {apiError && <Banner tone="bad">API error: {apiError}</Banner>}
      {failed.map(([name, err]) => <Banner key={name} tone="bad"><b>{name} failed:</b> {err}</Banner>)}
      {settled && Object.entries(settled.errors).map(([what, err]) => (
        <Banner key={what} tone="warn">Settlement couldn't check <b>{what}</b>: {err} (those legs stay as they were)</Banner>
      ))}

      {open && board ? (
        <LegDetailView boardId={board.id} slug={open.market_slug} p={p} onBack={() => setOpen(null)} />
      ) : (
        <div className="grid gap-3 lg:grid-cols-[312px_minmax(0,1fr)]">
          <div className="space-y-3">
            <Featured leg={legs?.featured ?? null} p={p} onOpen={setOpen} note={featuredNote} />
            <ComboPanel picked={picked} p={p} stats={cfg.stats} onClear={() => setPicked([])}
              onRemove={(k) => setPicked((old) => old.filter((x) => x.key !== k))}
              onAdd={(x) => setPicked((old) => old.some((y) => y.key === x.key) ? old : [...old, x])} />
            <Games day={p.date} games={dayGames} known={board?.games_known ?? false} selected={p.game}
              onSelect={(g) => set({ game: g })} onPrev={prev} onNext={next} prevDisabled={idx <= 0 && !laterWeek} />
          </div>

          <Card className="min-w-0">
            <Tabs<Tab> value={tab} onChange={setTab} tabs={[
              { id: 'board', label: 'Board' },
              { id: 'results', label: 'Results' },
              { id: 'skipped', label: `Skipped${board ? ` (${board.skipped_count + board.unmatched.length})` : ''}` },
            ]} />
            {tab === 'board' && (
              <>
                <div className="px-3 pt-3">
                  <Pills value={p.group} onChange={(v) => set({ group: v })}
                    options={[{ id: 'All', label: 'All' }, ...Object.keys(cfg.groups).map((g) => ({ id: g, label: g }))]} />
                </div>
                <FilterPanel p={p} set={set} cfg={cfg} safer={safer} onSafer={setSafer} />
                <div className="flex flex-wrap items-baseline justify-between gap-2 px-3 pb-2 pt-3">
                  <h3 className="text-lg font-bold">
                    {legs ? `${legs.legs.length} leg${legs.legs.length === 1 ? '' : 's'}` : 'Legs'}
                    {legs && <span className="ml-2 text-sm font-normal text-neutral-400">of {legs.total_matched} matched props this week{p.game ? ' · one game' : ''}</span>}
                  </h3>
                  {progress ? <Progress>{progress}</Progress>
                    : <span className="text-xs text-neutral-500">edge = p − (best ask + fee) · tick legs to check a combo · flag icon: click for details · click a row for the leg</span>}
                </div>
                {!legs ? <p className="p-6 text-center"><Progress>{progress ?? 'Loading…'}</Progress></p>
                  : legs.legs.length ? <BoardTable legs={legs.legs} p={p} onOpen={setOpen} safer={safer}
                      ticked={new Set(picked.map((x) => x.key))} tickKey={tickKey} onTick={tick} />
                  : <p className="p-6 text-center text-neutral-400">{failed.length ? 'No legs: a source failed (see above).'
                      : waiting > 0 ? 'No legs pass the filters yet; more of this day\'s games are loading.'
                      : dayGames.length > 0 && dayGames.every((g) => g.props === 0) ? 'Polymarket US hasn\'t listed player props for this day\'s games yet. They usually appear about 4 days before kickoff.'
                      : 'No legs pass the current filters on this day.'}</p>}
              </>
            )}
            {tab === 'results' && <ResultsTab key={settled?.at ?? 0} settledNote={settled?.settled ? `${settled.settled} settled just now` : null} p={p} stats={cfg.stats} />}
            {tab === 'skipped' && <SkippedTab board={board} />}
          </Card>
        </div>
      )}
    </Shell>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-[1440px] space-y-3 p-3 text-neutral-100">{children}</div>
}
