// Skipped tab (ported from the NBA app's web/src/results.tsx). The Results tab (pick log) comes in step 8.
import type { BoardSummary } from './api'

export function ResultsTab() {
  return <p className="p-6 text-center text-sm text-neutral-400">The pick log and results arrive with step 8.</p>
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
