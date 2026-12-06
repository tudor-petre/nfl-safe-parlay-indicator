// Pre-bet combo checker and "Log as placed", ported from the NBA app's web/src/combo.tsx.
// Never suggests or picks legs: it evaluates exactly the legs the user ticked (plus manual legs), and every
// number comes from /api/check.
import { useEffect, useState } from 'react'
import { api, type Check, type ManualRef, type Params, type Picked } from './api'
import { etDay, pct, price, signed, todayET } from './format'
import { Button, Card, Injury, TeamAccent } from './ui'

const FIELD = 'min-w-0 rounded-md border border-neutral-700 bg-neutral-950 px-2 py-1.5 text-sm text-neutral-100 focus:border-sky-500 focus:outline-none'

/** "2026-12-06:HOU-PIT" -> "HOU / PIT" */
const gameLabel = (k: string) => k.split(':')[1].replace('-', ' / ')

export function ComboPanel({ picked, onRemove, onAdd, onClear, p, stats }: {
  picked: Picked[]; onRemove: (key: string) => void; onAdd: (x: Picked) => void; onClear: () => void; p: Params; stats: string[]
}) {
  const [mult, setMult] = useState('')
  const [check, setCheck] = useState<Check | null>(null)
  const [checkErr, setCheckErr] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [logging, setLogging] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const m = Number(mult) > 1 ? Number(mult) : null

  useEffect(() => {
    if (picked.length < 2) { setCheck(null); return }
    const t = setTimeout(() => {
      api.check(picked.map((x) => x.leg), m).then((c) => { setCheck(c); setCheckErr(null) }).catch((e) => setCheckErr(String(e)))
    }, 300)  // debounce: typing the multiplier fires one check once input is idle for 300 ms
    return () => clearTimeout(t)
  }, [picked, m])

  return (
    <Card title="Combo checker" right={picked.length > 0
      ? <button onClick={() => { onClear(); setLogging(false) }} className="press text-xs font-semibold text-sky-400 hover:text-sky-300">Clear</button> : undefined}>
      <div className="p-3">
        {done && <p role="status" className="mb-3 rounded-md bg-emerald-950 px-3 py-2 text-sm text-emerald-300">{done}</p>}
        {picked.length === 0 ? (
          <p className="py-2 text-center text-sm text-neutral-400">Tick legs on the board, or add a leg you placed that isn't on it. Only the legs you pick are checked.</p>
        ) : (
          <ul className="divide-y divide-neutral-800 rounded-md border border-neutral-800">
            {picked.map((x) => (
              <li key={x.key} className="flex items-center gap-2 px-2.5 py-2 text-sm">
                <TeamAccent abbr={x.leg.team} className="h-7" />
                <div className="min-w-0 flex-1 leading-tight">
                  <div className="truncate font-medium text-neutral-100" title={x.leg.player}>{x.leg.player}</div>
                  <div className="truncate text-xs text-neutral-400"><b className="text-neutral-100">{x.leg.stat} {x.leg.line}+</b> · {x.leg.team} vs {x.leg.opponent} · {etDay(x.leg.kickoff)}</div>
                  <div className="truncate text-xs text-neutral-500" title={x.ref.manual ? x.leg.flag_text : undefined}>
                    <Injury status={x.leg.injury} />{x.ref.manual ? ` · ${x.leg.flag_text}` : ''}
                  </div>
                </div>
                <div className="text-right text-xs leading-tight tabular-nums">
                  <div className="font-bold">{x.leg.p_adj == null ? 'p —' : `p ${pct(x.leg.p_adj)}`}</div>
                  <div className="text-neutral-500">{x.leg.ask == null ? 'no price' : `ask ${price(x.leg.ask)}`}</div>
                </div>
                <button onClick={() => onRemove(x.key)} aria-label={`Remove ${x.leg.player} ${x.leg.stat} ${x.leg.line}+`}
                  className="press flex h-7 w-7 items-center justify-center rounded-full text-neutral-400 hover:bg-neutral-800 hover:text-neutral-100">×</button>
              </li>
            ))}
          </ul>
        )}

        <div className="mt-3">
          {adding
            ? <ManualLegForm p={p} stats={stats} onCancel={() => setAdding(false)} onResolved={(x) => { onAdd(x); setAdding(false); setDone(null) }} />
            : <button onClick={() => { setAdding(true); setDone(null) }} className="press text-sm font-semibold text-sky-400 hover:text-sky-300">+ Add a manual leg</button>}
        </div>

        {picked.length > 0 && (
          <div className="mt-3 border-t border-neutral-800 pt-3">
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="text-neutral-300">Quoted multiplier</span>
              <input inputMode="decimal" value={mult} onChange={(e) => setMult(e.target.value)} placeholder="e.g. 2.35" className={`${FIELD} w-24 text-right`} />
            </label>
            {picked.length < 2 ? <p className="mt-2 text-xs text-neutral-400">Pick at least 2 legs.</p>
              : checkErr ? <p className="mt-2 text-xs text-red-300">{checkErr}</p>
              : check && <CheckResult c={check} />}
            {picked.length >= 2 && (logging
              ? <LogForm picked={picked} multiplier={mult} p={p} onCancel={() => setLogging(false)}
                  onLogged={(msg) => { setDone(msg); setLogging(false); setMult(''); onClear() }} />
              : <div className="mt-3 flex justify-end"><Button primary onClick={() => setLogging(true)}>Log as placed</Button></div>)}
          </div>
        )}
      </div>
    </Card>
  )
}

function CheckResult({ c }: { c: Check }) {
  const rough = c.rough ? '≈ ' : ''
  return (
    <>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <Stat label="P(all hit)" value={c.p_all == null ? '—' : `${rough}${pct(c.p_all)}`} />
        <Stat label={c.rough ? 'Fair mult. (rough)' : 'Fair mult.'} value={c.fair_multiplier == null ? '—' : `${rough}${c.fair_multiplier.toFixed(2)}x`} />
        <Stat label="EV per $1" value={c.ev_per_dollar == null ? '—' : `${rough}${signed(c.ev_per_dollar, 3)}`}
          tone={c.ev_per_dollar == null ? undefined : c.ev_per_dollar >= 0 ? 'good' : 'bad'} />
      </div>
      <p className="mt-2 text-xs text-neutral-500">P = product of p (adj), legs treated as independent; EV = P × multiplier − 1.</p>
      {c.missing_p > 0 && <p className="mt-1 text-xs text-amber-300">{c.missing_p} leg{c.missing_p > 1 ? 's have' : ' has'} no p (a manual leg after kickoff), so these numbers can't be computed.</p>}
      {c.same_game.length > 0 && (
        <p className="mt-1 text-xs text-amber-300">
          <b>Rough:</b> legs share a game ({c.same_game.map(gameLabel).join(', ')}). NFL legs in one game move together
          (a QB and his receivers, both offenses in a shootout), so the real P(all hit) can be well above or below the product.
        </p>
      )}
      {c.same_player.length > 0 && (
        <p className="mt-1 text-xs text-amber-300">Same player twice ({c.same_player.join(', ')}): those legs are the most correlated of all.</p>
      )}
    </>
  )
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'good' | 'bad' }) {
  return (
    <div className="rounded-md border border-neutral-800 px-2 py-1.5 text-center">
      <div className="text-[11px] text-neutral-400">{label}</div>
      <div className={`font-bold tabular-nums ${tone === 'good' ? 'text-emerald-400' : tone === 'bad' ? 'text-red-400' : ''}`}>{value}</div>
    </div>
  )
}

/** Player, stat, line, game day -> resolved by the server: Statz player and game, the Polymarket market,
 *  p from his team's grids if the game hasn't kicked off. */
export function ManualLegForm({ p, stats, onResolved, onCancel, submitLabel = 'Add leg' }: {
  p: Params; stats: string[]; onResolved: (x: Picked) => void; onCancel: () => void; submitLabel?: string
}) {
  const [m, setM] = useState<ManualRef>({ player: '', stat: stats[0], line: 1, date: p.date ?? todayET() })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const ambiguous = err?.includes('pick one')
  const submit = () => {
    if (!m.player.trim() || !(m.line >= 1)) { setErr('Enter a player and a line (N or more, at least 1).'); return }
    setBusy(true)
    const ref = { ...m, player: m.player.trim(), statz_slug: m.statz_slug?.trim() || null }
    api.manualLeg(ref, p)
      .then((leg) => onResolved({ key: `manual:${ref.player}:${ref.stat}:${ref.line}:${ref.date}`, ref: { manual: ref }, leg }))
      .catch((e) => setErr(String(e).replace(/^Error: /, '')))
      .finally(() => setBusy(false))
  }
  return (
    <form className="pop grid gap-2 rounded-md border border-neutral-700 p-2.5" onSubmit={(e) => { e.preventDefault(); submit() }}>
      <input aria-label="Player" placeholder="Player name" value={m.player} onChange={(e) => setM({ ...m, player: e.target.value })} className={FIELD} autoFocus />
      <div className="grid grid-cols-[1fr_64px_1fr] gap-2">
        <select aria-label="Stat" value={m.stat} onChange={(e) => setM({ ...m, stat: e.target.value })} className={FIELD}>
          {stats.map((s) => <option key={s}>{s}</option>)}
        </select>
        <input aria-label="Line (N or more)" type="number" min={1} value={m.line} onChange={(e) => setM({ ...m, line: Number(e.target.value) })} className={`${FIELD} text-right`} />
        <input aria-label="Game day" type="date" value={m.date} onChange={(e) => setM({ ...m, date: e.target.value })} className={`${FIELD} [color-scheme:dark]`} />
      </div>
      {ambiguous && <input aria-label="Statz player id" placeholder="Statz id from the list below" value={m.statz_slug ?? ''} onChange={(e) => setM({ ...m, statz_slug: e.target.value })} className={FIELD} />}
      {err && <p className="text-xs text-red-300">{err}</p>}
      <p className="text-xs text-neutral-500">Looked up in Statz and on Polymarket US (one call, ~2 s). p comes from his team's games only before kickoff; the price only while the market is open.</p>
      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <button type="submit" disabled={busy} className="press rounded-full bg-sky-500 px-4 py-1.5 text-sm font-semibold text-neutral-950 hover:bg-sky-400 disabled:opacity-50">{busy ? 'Looking up…' : submitLabel}</button>
      </div>
    </form>
  )
}

function LogForm({ picked, multiplier, p, onLogged, onCancel }: { picked: Picked[]; multiplier: string; p: Params; onLogged: (msg: string) => void; onCancel: () => void }) {
  const [cost, setCost] = useState('')
  const [mult, setMult] = useState(multiplier)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const submit = () => {
    const c = Number(cost), x = Number(mult)
    if (!(c > 0) || !(x > 1)) { setErr('Cost must be more than $0 and the multiplier more than 1.'); return }
    setBusy(true)
    api.logCombo(picked.map((y) => y.ref), c, x, note, p)
      .then((r) => onLogged(r.message))
      .catch((e) => setErr(String(e).replace(/^Error: /, '')))
      .finally(() => setBusy(false))
  }
  return (
    <form className="pop mt-3 grid gap-2 rounded-md border border-sky-700 p-2.5 text-sm" onSubmit={(e) => { e.preventDefault(); submit() }}>
      <div className="font-semibold">Log the combo you placed</div>
      <p className="text-xs text-neutral-400">Each leg is saved as it is right now (ask, p, edge, streak, injury, flags). Only this multiplier is stored; later price moves are ignored.</p>
      <div className="grid grid-cols-2 gap-2">
        <label className="grid gap-1"><span className="text-xs text-neutral-400">Cost ($)</span>
          <input inputMode="decimal" value={cost} onChange={(e) => setCost(e.target.value)} className={`${FIELD} text-right`} autoFocus /></label>
        <label className="grid gap-1"><span className="text-xs text-neutral-400">Multiplier at placement</span>
          <input inputMode="decimal" value={mult} onChange={(e) => setMult(e.target.value)} className={`${FIELD} text-right`} /></label>
      </div>
      <input aria-label="Note" placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} className={FIELD} />
      {err && <p className="text-xs text-red-300">{err}</p>}
      <div className="flex justify-end gap-2">
        <Button onClick={onCancel}>Cancel</Button>
        <button type="submit" disabled={busy} className="press rounded-full bg-sky-500 px-4 py-1.5 text-sm font-semibold text-neutral-950 hover:bg-sky-400 disabled:opacity-50">{busy ? 'Saving…' : `Log ${picked.length}-leg combo`}</button>
      </div>
    </form>
  )
}
