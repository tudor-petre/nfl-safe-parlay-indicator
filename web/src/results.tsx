// Results (pick log) and Skipped tabs, ported from the NBA app's web/src/results.tsx.
import { useEffect, useState } from 'react'
import { api, type BoardSummary, type CalRow, type Results } from './api'
import { money, pct, price, shortDate, signed } from './format'
import { Chip, EdgeBadge, TeamAccent, TH } from './ui'

const STATUS_TONE: Record<string, 'good' | 'bad' | 'mute' | 'warn'> = { hit: 'good', miss: 'bad', void: 'mute', pending: 'warn' }

export function ResultsTab() {
  const [r, setR] = useState<Results | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [settled, setSettled] = useState<{ settled: number; errors: Record<string, string> } | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const load = () => api.results().then(setR).catch((e) => setErr(String(e)))
  // Opening the tab settles whatever has finished (Polymarket first, then Statz), then shows the log.
  useEffect(() => {
    api.settle().then(setSettled).catch((e) => setSettled({ settled: 0, errors: { API: String(e) } })).finally(load)
  }, [])

  const byHand = (slug: string, result: 'hit' | 'miss' | 'void') => {
    setBusy(slug)
    api.settleByHand(slug, result).then(load).catch((e) => setErr(String(e))).finally(() => setBusy(null))
  }

  if (err) return <p className="p-6 text-center text-red-300">Couldn't load the pick log: {err}</p>
  if (!r) return <p className="p-6 text-center"><span role="status" className="text-neutral-400">Settling finished games and loading the pick log…</span></p>
  const s = r.summary
  return (
    <div className="pb-3">
      <p className="px-4 pt-3 text-xs text-neutral-500">
        Pick log <code className="text-neutral-300">{r.path}</code> · settled from Polymarket (Statz until Polymarket resolves) when this tab opens
        {settled?.settled ? ` · ${settled.settled} settled just now` : ''}
      </p>
      {settled && Object.entries(settled.errors).map(([what, e]) => (
        <p key={what} className="mx-4 mt-2 rounded-lg border border-amber-900 bg-amber-950/60 px-3 py-1.5 text-xs text-amber-200">Couldn't check <b>{what}</b>: {e} (those picks stay as they were)</p>
      ))}
      {!s ? (
        <p className="p-8 text-center text-neutral-400">No picks logged yet. Open a leg and press <b className="text-neutral-100">☆ Log pick</b>.</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 px-4 pt-3 md:grid-cols-5">
            <Tile k="Record (hit–miss)" v={`${s.hits}–${s.misses}`} />
            <Tile k="Hit rate" v={pct(s.hit_rate)} />
            <Tile k="Staked (1 contract each)" v={`$${s.staked.toFixed(2)}`} />
            <Tile k="P&L" v={money(s.pnl)} tone={s.pnl >= 0 ? 'good' : 'bad'} />
            <Tile k="P&L per $1" v={s.pnl_per_dollar == null ? '—' : signed(s.pnl_per_dollar, 3)} tone={(s.pnl_per_dollar ?? 0) >= 0 ? 'good' : 'bad'} />
          </div>
          <p className="px-4 pt-2 text-xs text-neutral-500">
            {s.voids} void (no snap: settled at the last fair price, P&L {money(s.void_pnl)}; left out of hit rate, P&L per $1 and calibration) · {s.pending} pending
          </p>
          {r.calibration && (
            <div className="mt-3 grid border-y border-neutral-800 md:grid-cols-2 md:divide-x md:divide-neutral-800">
              <Calibration title="Calibration by p (adj)" rows={r.calibration.p_adj} />
              <Calibration title="Calibration by p (raw)" rows={r.calibration.p_raw} />
            </div>
          )}
          <div className="mt-2 overflow-x-auto">
            <table className="w-full whitespace-nowrap text-[13px]">
              <thead className="border-b border-neutral-800 text-left">
                <tr>
                  <th className={TH}>Game day</th><th className={TH}>Player</th><th className={TH}>Leg</th><th className={TH}>Status</th>
                  <th className={`${TH} text-right`}>Actual</th><th className={`${TH} text-right`}>P&L</th><th className={`${TH} text-right`}>Cost</th>
                  <th className={`${TH} text-right`}>p adj</th><th className={`${TH} text-center`}>Edge adj</th><th className={TH}>Settled by / note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-neutral-800/70">
                {r.picks.map((k) => {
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
        </>
      )}
    </div>
  )
}

function Tile({ k, v, tone }: { k: string; v: string; tone?: 'good' | 'bad' }) {
  return (
    <div className="rounded-lg border border-neutral-800 px-3 py-2">
      <div className="text-[11px] uppercase tracking-wide text-neutral-400">{k}</div>
      <div className={`mt-0.5 text-2xl font-bold tabular-nums ${tone === 'good' ? 'text-emerald-400' : tone === 'bad' ? 'text-red-400' : ''}`}>{v}</div>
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
