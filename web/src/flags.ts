// One flag icon per leg and the plain-language explanation of each flag, built only from fields the
// API already sends (flags are computed in nfl_spi.filters; this only words them).
import type { Leg, Params } from './api'

export type FlagLevel = 'red' | 'orange' | 'yellow' | 'grey'

/** Icon colour: injury (red) > projection below the line (orange) > usage only (yellow) > anything else
 *  set or not computable (grey). null = no flags at all. */
export function flagLevel(l: Leg): FlagLevel | null {
  if (l.flag_injury) return 'red'
  if (l.flag_projection) return 'orange'
  if (l.flag_usage) return 'yellow'
  const others = [l.flag_short_week, l.flag_blowout, l.flag_weather, l.team_mismatch].some(Boolean)
    || [l.flag_usage, l.flag_short_week, l.flag_blowout, l.flag_projection, l.flag_weather].some((f) => f === null)
  return others ? 'grey' : null
}

const YARDS = ['PASS YDS', 'RUSH YDS', 'REC YDS', 'SCRIM YDS']
const TDS = ['PASS TD', 'ANY TD']

/** Two decimals, or three when two would read the same as the threshold (0.749 vs 0.75). */
const ratio = (x: number | null, threshold: number) =>
  x == null ? '—' : x.toFixed(2) === threshold.toFixed(2) ? x.toFixed(3) : x.toFixed(2)

/** "18 mph wind · 0.12 in/hr precipitation · snow · 34°F" */
const conditions = (l: Leg) => [
  `${Math.round(l.weather_wind ?? 0)} mph wind`,
  `${(l.weather_precip ?? 0).toFixed(2)} in/hr precipitation`,
  ...(l.weather_snow ? ['snow'] : []),
  `${Math.round(l.weather_temp ?? 0)}°F`,
].join(' · ')

export type Explanation = { label: string; text: string; tone: FlagLevel }

/** One entry per flag that is on or can't be computed, in icon-priority order. */
export function flagExplanations(l: Leg, p: Params): Explanation[] {
  const out: Explanation[] = []
  const margin = YARDS.includes(l.stat) ? p.proj_yds : TDS.includes(l.stat) ? p.proj_td : p.proj_count
  if (l.flag_injury) {
    const what = l.injury_reserve ? `on a reserve list (${l.injury})` : `listed ${l.injury}`
    out.push({ label: 'Injury', tone: 'red', text: `He is ${what} on the injury report${l.injury_note ? `: ${l.injury_note}` : '.'}` })
  }
  if (l.flag_projection) {
    out.push({ label: 'Projection below the line', tone: 'orange', text: `Statz projects ${l.projection?.toFixed(1)} ${l.stat} for this game; the filter wants at least ${l.line} + ${margin} = ${l.line + margin}.` })
  } else if (l.flag_projection === null) {
    out.push({ label: 'Projection unknown', tone: 'grey', text: `Statz has no ${l.stat} projection for him this week, so this check can't run (it never hides the leg).` })
  }
  if (l.flag_usage) {
    out.push({ label: 'Usage dropping', tone: 'yellow', text: `His last 3 games' attempts / carries / targets are ${ratio(l.usage_ratio, p.usage_ratio)}× his window average (flagged below ${p.usage_ratio}×): his role may be shrinking.` })
  } else if (l.flag_usage === null) {
    out.push({ label: 'Usage unknown', tone: 'grey', text: `No usage measure for ${l.stat} (or fewer than 3 games with one), so this check can't run.` })
  }
  if (l.flag_short_week) out.push({ label: 'Short week', tone: 'grey', text: `His team plays within ${p.short_days} days of its previous game.` })
  else if (l.flag_short_week === null) out.push({ label: 'Short week unknown', tone: 'grey', text: `The team's previous game date isn't known, so this check can't run.` })
  if (l.flag_blowout) out.push({ label: 'Blowout risk', tone: 'grey', text: `One side's Statz win chance is ${p.blowout}% or more: starters may sit late in the game.` })
  else if (l.flag_blowout === null) out.push({ label: 'Blowout unknown', tone: 'grey', text: `Statz has no win probabilities for this game, so this check can't run.` })
  if (l.flag_weather) {
    out.push({ label: 'Bad weather', tone: 'grey', text: `At kickoff: ${conditions(l)} (open-air stadium). Wind and a wet ball hurt passing and catching.` })
  } else if (l.flag_weather === null) {
    const text = l.weather_roof === 'retractable'
      ? `Retractable roof, which may be closed.${l.weather_wind != null ? ` Outside at kickoff: ${conditions(l)}.` : ''}`
      : `No kickoff forecast for this stadium${l.weather_error ? ` (${l.weather_error})` : ''}, so this check can't run.`
    out.push({ label: 'Weather?', tone: 'grey', text })
  }
  if (l.team_mismatch) out.push({ label: 'Team mismatch', tone: 'grey', text: `Polymarket lists him on ${l.team} but Statz has him on ${l.statz_team}: a trade, or a different player with the same name.` })
  return out
}

export const FLAG_COLOR: Record<FlagLevel, string> = {
  red: 'text-red-400', orange: 'text-orange-400', yellow: 'text-yellow-300', grey: 'text-neutral-400',
}
