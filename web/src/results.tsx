// Results (pick log) and Skipped tabs, ported from the NBA app's web/src/results.tsx.
import { useEffect, useState } from 'react'
import { api, type BoardSummary, type Results } from './api'
import { price, shortDate } from './format'
import { Chip, EdgeBadge, TeamAccent, TH } from './ui'

const STATUS_TONE: Record<string, 'good' | 'bad' | 'mute' | 'warn'> = { hit: 'good', miss: 'bad', void: 'mute', pending: 'warn' }

export function ResultsTab() {
  const [r, setR] = useState<Results | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { api.results().then(setR).catch((e) => setErr(String(e))) }, [])

  if (err) return <p className="p-6 text-center text-red-300">Couldn't load the pick log: {err}</p>
  if (!r) return <p className="p-6 text-center text-neutral-400">Loading…</p>
  return (
    <div className="pb-3">
      <p className="px-4 pt-3 text-xs text-neutral-500">
        Pick log <code className="text-neutral-300">{r.path}</code> · {r.count} pick{r.count === 1 ? '' : 's'}, {r.pending} pending
      </p>
      {r.count === 0 ? (
        <p className="p-8 text-center text-neutral-400">No picks logged yet. Open a leg and press <b className="text-neutral-100">☆ Log pick</b>.</p>
      ) : (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full whitespace-nowrap text-[13px]">
            <thead className="border-y border-neutral-800 text-left">
              <tr>
                <th className={TH}>Game day</th><th className={TH}>Player</th><th className={TH}>Leg</th><th className={TH}>Status</th>
                <th className={`${TH} text-right`}>Cost</th><th className={TH}>Price</th><th className={`${TH} text-right`}>p adj</th>
                <th className={`${TH} text-center`}>Edge adj</th><th className={TH}>Streak</th><th className={TH}>Injury</th><th className={TH}>Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-800/70">
              {r.picks.map((k) => {
                const status = String(k.status)
                return (
                  <tr key={String(k.market_slug)}>
                    <td className="px-1.5 py-2 text-neutral-400">{shortDate(String(k.game_date))}</td>
                    <td className="px-1.5">
                      <span className="inline-flex items-center gap-2"><TeamAccent abbr={String(k.team)} className="h-5" />{k.player}
                        <span className="text-xs text-neutral-500">{k.team} vs {k.opponent}</span></span>
                    </td>
                    <td className="px-1.5 font-semibold">{k.stat} {k.line}+</td>
                    <td className="px-1.5"><Chip tone={STATUS_TONE[status.split(' ')[0]] ?? 'mute'}>{status}</Chip></td>
                    <td className="px-1.5 text-right tabular-nums">{price(k.cost as number, 3)}</td>
                    <td className="px-1.5 text-xs text-neutral-400">{k.price_source === 'book' ? 'book fill' : 'event ask'}</td>
                    <td className="px-1.5 text-right tabular-nums">{price(k.p_adj as number, 3)}</td>
                    <td className="px-1.5 text-center"><EdgeBadge edge={k.edge_adj as number | null} /></td>
                    <td className="px-1.5">{k.streak} <span className="text-xs text-neutral-500">({k.streak_season} this yr)</span></td>
                    <td className="px-1.5">{k.injury}</td>
                    <td className="max-w-48 truncate px-1.5 text-xs text-neutral-400" title={String(k.flags ?? '')}>{k.flags || '—'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="px-4 pt-3 text-xs text-neutral-500">Settlement (hit / miss / void, P&L, calibration) comes next.</p>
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
