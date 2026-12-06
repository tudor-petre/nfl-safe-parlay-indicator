// Results tab (combo log, leg calibration, old single picks) and Skipped tab, ported from the NBA app's
// web/src/results.tsx. NFL: legs settle from Polymarket first (Statz until it resolves); a leg neither can
// settle (a Statz blank, a manual leg without a market) has hit / miss / void buttons once its game kicked off.
import { useCallback, useEffect, useState } from 'react'
import { api, type BoardSummary, type CalRow, type Combo, type ComboLeg, type Params, type Pick, type Result, type Results, type Source } from './api'
import { ManualLegForm } from './combo'
import { etDateTime, money, pct, price, shortDate, signed } from './format'
import { Button, Chip, EdgeBadge, Pills, TeamAccent, TH } from './ui'

const STATUS_TONE: Record<string, 'good' | 'bad' | 'mute' | 'warn'> = { hit: 'good', miss: 'bad', void: 'mute', pending: 'warn' }
const COMBO_TONE: Record<string, 'good' | 'bad' | 'mute' | 'warn'> = { won: 'good', lost: 'bad', 'settled (LFMP)': 'mute', pending: 'mute', 'needs review': 'warn' }
const FIELD = 'rounded-md border border-neutral-700 bg-neutral-950 px-2 py-1 text-right text-sm text-neutral-100 focus:border-sky-500 focus:outline-none'
const gameLabel = (k: string) => k.split(':')[1].replace('-', ' / ')

/** Settlement runs on page load and on Refresh (App); this tab reloads after each run. */
export function ResultsTab({ settledNote, p, stats }: { settledNote: string | null; p: Params; stats: string[] }) {
  const [r, setR] = useState<Results | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [source, setSource] = useState<Source>('all')
  const [showSingle, setShowSingle] = useState(false)
  const load = useCallback(() => { api.results(source).then((x) => { setR(x); setErr(null) }).catch((e) => setErr(String(e))) }, [source])
  useEffect(load, [load])

  if (err && !r) return <p className="p-6 text-center text-red-300">Couldn't load results: {err}</p>
  if (!r) return <p className="p-6 text-center"><span role="status" className="text-neutral-400">Loading results…</span></p>
  const s = r.summary
  return (
    <div className="pb-3">
      <p className="px-4 pt-3 text-xs text-neutral-500">
        Combo log <code className="text-neutral-300">{r.paths.combos}</code> + <code className="text-neutral-300">{r.paths.legs}</code> · legs settled from
        Polymarket (Statz until Polymarket resolves) on page load and Refresh{settledNote ? ` · ${settledNote}` : ''}
      </p>
      {err && <p className="px-4 pt-2 text-xs text-red-300">{err}</p>}
      {!s ? (
        <p className="px-6 py-8 text-center text-neutral-400">No combos logged yet. Tick legs on the board (or add manual legs), then press <b className="text-neutral-100">Log as placed</b>.</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 px-4 pt-3 md:grid-cols-5">
            <Tile k="Record (won–lost)" v={`${s.won}–${s.lost}`} sub={s.lfmp ? `+ ${s.lfmp} settled at LFMP` : undefined} />
            <Tile k="Cost" v={`$${s.cost.toFixed(2)}`} />
            <Tile k="Payout" v={`$${s.payout.toFixed(2)}`} />
            <Tile k="P&L" v={money(s.pnl)} tone={s.pnl >= 0 ? 'good' : 'bad'} />
            <Tile k="ROI" v={s.roi == null ? '—' : `${signed(s.roi * 100)}%`} tone={(s.roi ?? 0) >= 0 ? 'good' : 'bad'} />
          </div>
          <p className="px-4 pt-2 text-xs text-neutral-500">Settled combos only · {s.review} need review · {s.pending} pending</p>
          <h3 className="px-4 pb-2 pt-4 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Combos</h3>
          <div className="space-y-3 px-3">
            {r.combos.map((c) => <ComboCard key={c.combo_id} c={c} p={p} stats={stats} onChange={load} />)}
          </div>
        </>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-neutral-800 px-4 pt-4">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Leg calibration</h3>
        <Pills value={source} onChange={setSource} options={[{ id: 'all', label: 'All legs' }, { id: 'combo', label: 'Combo legs' }, { id: 'single', label: 'Single picks' }]} />
      </div>
      <p className="px-4 pt-1 text-xs text-neutral-500">Every settled hit / miss leg: combo legs and the old single picks. Voids, pending legs and legs without p are left out.</p>
      <div className="mt-2 grid border-y border-neutral-800 md:grid-cols-2 md:divide-x md:divide-neutral-800">
        <Calibration title="By p (adj)" rows={r.calibration.p_adj} />
        <Calibration title="By p (raw)" rows={r.calibration.p_raw} />
      </div>
      {r.single && (
        <div className="pt-3">
          <button onClick={() => setShowSingle(!showSingle)} aria-expanded={showSingle}
            className="press flex w-full items-center justify-between px-4 py-2 text-left hover:bg-neutral-800/40">
            <span className="text-sm font-semibold">Single picks (history)
              <span className="ml-2 font-normal text-neutral-400">{r.single.summary.hits}–{r.single.summary.misses} · P&L per contract {signed(r.single.summary.pnl, 2)} · <code>{r.paths.single}</code></span></span>
            <span aria-hidden className="text-neutral-400">{showSingle ? '▴' : '▾'}</span>
          </button>
          {showSingle && <PicksTable picks={r.single.picks} onChange={load} onError={setErr} />}
        </div>
      )}
    </div>
  )
}

function ComboCard({ c, p, stats, onChange }: { c: Combo; p: Params; stats: string[]; onChange: () => void }) {
  const [editing, setEditing] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [adding, setAdding] = useState(false)
  const [cost, setCost] = useState(String(c.cost))
  const [mult, setMult] = useState(String(c.multiplier))
  const [note, setNote] = useState(c.note ?? '')
  const [err, setErr] = useState<string | null>(null)
  const run = (pr: Promise<unknown>, after?: () => void) => pr.then(() => { setErr(null); after?.(); onChange() }).catch((e) => setErr(String(e).replace(/^Error: /, '')))
  const save = () => run(api.editCombo(c.combo_id, { cost: Number(cost), multiplier: Number(mult), note }), () => setEditing(false))
  const rough = c.same_game.length > 0
  return (
    <section className="rounded-lg border border-neutral-800">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-neutral-800 px-3 py-2.5">
        <Chip tone={COMBO_TONE[c.status] ?? 'mute'}>{c.status}</Chip>
        <span className="text-sm text-neutral-400">{etDateTime(c.placed_at)} ET · {c.legs.length} legs{c.waiting_on ? ` · waiting on ${shortDate(c.waiting_on)}` : ''}</span>
        {editing ? (
          <span className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-1">$<input aria-label="Cost" inputMode="decimal" value={cost} onChange={(e) => setCost(e.target.value)} className={`${FIELD} w-20`} /></label>
            <label className="flex items-center gap-1"><input aria-label="Multiplier" inputMode="decimal" value={mult} onChange={(e) => setMult(e.target.value)} className={`${FIELD} w-20`} />x</label>
            <input aria-label="Note" placeholder="note" value={note} onChange={(e) => setNote(e.target.value)} className={`${FIELD} text-left`} />
          </span>
        ) : (
          <span className="text-sm tabular-nums">
            <b>${c.cost.toFixed(2)}</b> at <b>{c.multiplier}x</b>
            <span className="text-neutral-400"> · fair {c.fair_multiplier == null ? '—' : `${rough ? '≈ ' : ''}${c.fair_multiplier.toFixed(2)}x${rough ? ' (rough)' : ''}`}</span>
            {c.payout != null && <span> · payout <b>${c.payout.toFixed(2)}</b> <span className={(c.pnl ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}>{money(c.pnl ?? 0)}</span></span>}
            {c.note && <span className="text-neutral-400"> · {c.note}</span>}
          </span>
        )}
        <span className="ml-auto flex items-center gap-2">
          {editing ? (<><Button onClick={() => { setEditing(false); setAdding(false) }}>Done</Button><Button primary onClick={save}>Save</Button></>)
            : confirmDelete ? (<><span className="text-sm text-red-300">Delete this combo and its legs?</span><Button onClick={() => setConfirmDelete(false)}>No</Button>
                <button onClick={() => run(api.deleteCombo(c.combo_id))} className="press rounded-full bg-red-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-red-500">Delete</button></>)
            : (<><Button onClick={() => setEditing(true)}>Edit</Button><Button onClick={() => setConfirmDelete(true)}>Delete</Button></>)}
        </span>
      </div>
      {err && <p className="px-3 pt-2 text-xs text-red-300">{err}</p>}
      <div className="overflow-x-auto">
        <table className="w-full whitespace-nowrap text-[13px]">
          <thead className="text-left"><tr>
            <th className={`${TH} pl-3`}>Leg</th><th className={`${TH} text-right`}>p adj</th><th className={`${TH} text-right`}>Ask</th>
            <th className={TH}>Result</th><th className={`${TH} text-right`}>Actual</th><th className={TH}>Injury</th><th className={TH}>Settled by / note</th><th />
          </tr></thead>
          <tbody className="divide-y divide-neutral-800/70">
            {c.legs.map((l) => <LegRow key={l.leg_no} c={c} l={l} editing={editing} run={run} />)}
          </tbody>
        </table>
      </div>
      {rough && (
        <p className="px-3 pt-2 text-xs text-amber-300">Same game: {c.same_game.map(gameLabel).join(', ')}. NFL legs in one game move together, so the fair multiplier (1 / product of p adj) is rough.</p>
      )}
      {c.same_player.length > 0 && <p className="px-3 pt-1 text-xs text-amber-300">Same player twice: {c.same_player.join(', ')}.</p>}
      {editing && (
        <div className="px-3 pt-2">
          {adding ? <ManualLegForm p={p} stats={stats} submitLabel="Add to combo" onCancel={() => setAdding(false)}
              onResolved={(x) => run(api.addComboLeg(c.combo_id, x.ref, p), () => setAdding(false))} />
            : <button onClick={() => setAdding(true)} className="press text-sm font-semibold text-sky-400 hover:text-sky-300">+ Add a manual leg</button>}
        </div>
      )}
      <div className="h-2.5" />
    </section>
  )
}

function LegRow({ c, l, editing, run }: { c: Combo; l: ComboLeg; editing: boolean; run: (p: Promise<unknown>) => void }) {
  const [lfmp, setLfmp] = useState(l.lfmp == null ? '' : String(l.lfmp))
  const started = Date.parse(l.kickoff) <= Date.now()
  const byHand = (res: Result) => run(api.settleComboLeg(c.combo_id, l.leg_no, res))
  return (
    <tr>
      <td className="py-2 pl-3 pr-1.5">
        <span className="inline-flex items-center gap-2"><TeamAccent abbr={l.team} className="h-5" />
          <span><b>{l.stat} {l.line}+</b> {l.player} <span className="text-xs text-neutral-500">{l.team} vs {l.opponent} · {shortDate(l.game_date)}{l.source === 'manual' ? ' · manual' : ''}</span></span>
        </span>
      </td>
      <td className="px-1.5 text-right tabular-nums">{price(l.p_adj, 3)}</td>
      <td className="px-1.5 text-right tabular-nums text-neutral-400">{price(l.ask)}</td>
      <td className="px-1.5">
        <Chip tone={STATUS_TONE[l.status] ?? 'mute'}>{l.status}</Chip>
        {l.status === 'void' && (
          <span className="ml-2 inline-flex items-center gap-1.5 text-xs">
            <span className="text-neutral-400">LFMP</span>
            <input aria-label={`Last fair market price for ${l.player}`} inputMode="decimal" value={lfmp} onChange={(e) => setLfmp(e.target.value)} placeholder="0.00" className={`${FIELD} w-16 py-0.5`} />
            <button onClick={() => run(api.setLfmp(c.combo_id, l.leg_no, lfmp === '' ? null : Number(lfmp)))}
              className="press rounded-full border border-neutral-700 px-2 py-0.5 font-semibold hover:bg-neutral-800">Confirm</button>
            {l.settlement_px != null && l.lfmp == null && (
              <button onClick={() => setLfmp(String(l.settlement_px))} className="press text-sky-400 hover:text-sky-300"
                title="The price Polymarket US resolved this leg's market at. No NFL void has been seen yet: check it before confirming.">
                use market's {price(l.settlement_px)}?
              </button>
            )}
          </span>
        )}
      </td>
      <td className="px-1.5 text-right font-semibold tabular-nums">{l.actual ?? '—'}</td>
      <td className="px-1.5">{l.injury}</td>
      <td className="px-1.5 text-xs text-neutral-400">
        {l.status === 'pending' && started ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="max-w-48 truncate" title={l.note || ''}>{l.note || 'waiting for the result'}</span>
            {(['hit', 'miss', 'void'] as const).map((res) => (
              <button key={res} onClick={() => byHand(res)} title={res === 'void' ? 'No snap or postponed: void, then confirm its LFMP' : `Settle as a ${res} by hand`}
                className="press rounded-full border border-neutral-700 px-2 py-0.5 text-[11px] text-neutral-200 hover:bg-neutral-800">{res}</button>
            ))}
          </span>
        ) : (
          <span className="block max-w-64 truncate" title={`${l.flags ?? ''} ${l.note ?? ''}`}>{[l.settled_by, l.note || (l.status === 'pending' ? 'not kicked off' : '')].filter(Boolean).join(' · ') || '—'}</span>
        )}
      </td>
      <td className="px-1.5 text-right">
        {editing && c.legs.length > 2 && (
          <button onClick={() => run(api.removeComboLeg(c.combo_id, l.leg_no))} aria-label={`Remove ${l.player} from this combo`}
            className="press rounded-full px-2 py-0.5 text-neutral-400 hover:bg-neutral-800 hover:text-red-300">×</button>
        )}
      </td>
    </tr>
  )
}

/** The old single-pick log: read-only history, plus hit / miss / void by hand for a pick still pending. */
function PicksTable({ picks, onChange, onError }: { picks: Pick[]; onChange: () => void; onError: (e: string) => void }) {
  const [busy, setBusy] = useState<string | null>(null)
  const byHand = (slug: string, result: Result) => {
    setBusy(slug)
    api.settleByHand(slug, result).then(onChange).catch((e) => onError(String(e))).finally(() => setBusy(null))
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full whitespace-nowrap text-[13px]">
        <thead className="border-b border-neutral-800 text-left">
          <tr>
            <th className={TH}>Game day</th><th className={TH}>Player</th><th className={TH}>Leg</th><th className={TH}>Status</th>
            <th className={`${TH} text-right`}>Actual</th><th className={`${TH} text-right`}>P&L</th><th className={`${TH} text-right`}>Cost</th>
            <th className={`${TH} text-right`}>p adj</th><th className={`${TH} text-center`}>Edge adj</th><th className={TH}>Settled by / note</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-neutral-800/70">
          {picks.map((k) => {
            const status = String(k.status)
            const pnl = k.pnl as number | null
            const slug = String(k.market_slug)
            return (
              <tr key={slug}>
                <td className="px-1.5 py-2 text-neutral-400">{shortDate(String(k.game_date))}</td>
                <td className="px-1.5">
                  <span className="inline-flex items-center gap-2"><TeamAccent abbr={String(k.team)} className="h-5" />{k.player}
                    <span className="text-xs text-neutral-500">{k.team} vs {k.opponent}</span></span>
                </td>
                <td className="px-1.5 font-semibold">{k.stat} {k.line}+</td>
                <td className="px-1.5"><Chip tone={STATUS_TONE[status] ?? 'mute'}>{status}</Chip></td>
                <td className="px-1.5 text-right tabular-nums">{k.actual ?? '—'}</td>
                <td className={`px-1.5 text-right tabular-nums font-semibold ${pnl == null ? 'text-neutral-500' : pnl > 0 ? 'text-emerald-400' : pnl < 0 ? 'text-red-400' : ''}`}>{pnl == null ? '—' : signed(pnl, 3)}</td>
                <td className="px-1.5 text-right tabular-nums" title={k.price_source === 'book' ? 'book fill + fee' : 'event ask + fee'}>{price(k.cost as number, 3)}</td>
                <td className="px-1.5 text-right tabular-nums">{price(k.p_adj as number, 3)}</td>
                <td className="px-1.5 text-center"><EdgeBadge edge={k.edge_adj as number | null} /></td>
                <td className="px-1.5 text-xs text-neutral-400">
                  {status === 'pending' ? (
                    <span className="inline-flex items-center gap-1.5">
                      <span className="max-w-56 truncate" title={String(k.note || '')}>{k.note || 'waiting for the result'}</span>
                      {(['hit', 'miss', 'void'] as const).map((res) => (
                        <button key={res} disabled={busy === slug} onClick={() => byHand(slug, res)}
                          title={res === 'void' ? 'He didn\'t play: settle as a refund (P&L 0)' : `Settle as a ${res} by hand`}
                          className="press rounded-full border border-neutral-700 px-2 py-0.5 text-[11px] text-neutral-200 hover:bg-neutral-800 disabled:opacity-50">{res}</button>
                      ))}
                    </span>
                  ) : (
                    <span className="block max-w-72 truncate" title={String(k.note || '')}>{k.settled_by}{k.note ? ` · ${k.note}` : ''}</span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Tile({ k, v, tone, sub }: { k: string; v: string; tone?: 'good' | 'bad'; sub?: string }) {
  return (
    <div className="rounded-lg border border-neutral-800 px-3 py-2">
      <div className="text-[11px] uppercase tracking-wide text-neutral-400">{k}</div>
      <div className={`mt-0.5 text-2xl font-bold tabular-nums ${tone === 'good' ? 'text-emerald-400' : tone === 'bad' ? 'text-red-400' : ''}`}>{v}</div>
      {sub && <div className="text-xs text-neutral-500">{sub}</div>}
    </div>
  )
}

function Calibration({ title, rows }: { title: string; rows: CalRow[] }) {
  return (
    <div className="px-4 py-3">
      <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">{title}</h3>
      <table className="w-full text-[13px] tabular-nums">
        <thead><tr className="text-left"><th className={TH}>Bucket</th><th className={`${TH} text-right`}>Picks</th><th className={`${TH} text-right`}>Predicted</th><th className={`${TH} text-right`}>Actual</th></tr></thead>
        <tbody className="divide-y divide-neutral-800/70">
          {rows.map((b) => (
            <tr key={b.bucket}>
              <td className="px-1.5 py-1.5">{b.bucket}%</td>
              <td className="px-1.5 text-right">{b.picks}</td>
              <td className="px-1.5 text-right">{pct(b.predicted)}</td>
              <td className="px-1.5 text-right font-semibold">{pct(b.actual)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SkippedTab({ board }: { board: BoardSummary | null }) {
  if (!board) return <p className="p-6 text-center text-neutral-400">Loading…</p>
  const errs = Object.entries(board.statz_errors)
  return (
    <div className="space-y-5 p-4 text-sm">
      <section>
        <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Unmatched props <span className="font-normal text-neutral-400">({board.unmatched.length} players)</span></h3>
        {board.unmatched.length === 0 ? <p className="text-neutral-400">Every listed prop matched a Statz player.</p> : (
          <table className="w-full"><tbody>
            {board.unmatched.map((u) => (
              <tr key={`${u.player}-${u.team}-${u.reason}`} className="border-t border-neutral-800">
                <td className="py-1 pr-3">{u.player} <span className="text-neutral-400">{u.team}</span></td>
                <td className="text-neutral-300">{u.reason}</td>
                <td className="text-right text-neutral-400">{u.props} props</td>
              </tr>
            ))}
          </tbody></table>
        )}
      </section>
      <section>
        <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Skipped markets <span className="font-normal text-neutral-400">({board.skipped_count})</span></h3>
        {board.skipped.length === 0 ? <p className="text-neutral-400">None.</p> : (
          <ul>{board.skipped.map((s) => <li key={s} className="border-t border-neutral-800 py-1 text-neutral-300"><span className="text-neutral-100">{s.split(': ')[0]}</span>: {s.split(': ').slice(1).join(': ')}</li>)}</ul>
        )}
      </section>
      {board.games.some((g) => g.status.startsWith('error')) && (
        <section>
          <h3 className="mb-1 font-semibold text-red-300">Games that failed to load</h3>
          <ul>{board.games.filter((g) => g.status.startsWith('error')).map((g) => (
            <li key={g.slug ?? `${g.away.abbr}-${g.home.abbr}`} className="border-t border-neutral-800 py-1"><b>{g.away.abbr} @ {g.home.abbr}</b>: {g.status.replace(/^error: /, '')}</li>
          ))}</ul>
        </section>
      )}
      {errs.length > 0 && (
        <section>
          <h3 className="mb-1 font-semibold text-amber-300">Statz errors ({errs.length})</h3>
          <ul>{errs.map(([what, e]) => <li key={what} className="border-t border-neutral-800 py-1"><b>{what}</b>: <span className="text-neutral-300">{e}</span></li>)}</ul>
        </section>
      )}
    </div>
  )
}
