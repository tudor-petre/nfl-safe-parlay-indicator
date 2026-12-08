// One flag icon per leg and the plain-language explanation of each flag, built only from fields the
// API already sends (flags are computed in nfl_spi.filters; this only words them).
import type { Leg, Params } from './api'

export type FlagLevel = 'red' | 'orange' | 'yellow' | 'grey' | 'weather' | 'weatherUnknown'

/** Icon colour: injury (red) > projection below the line (orange) > usage or tough defense (yellow) > anything else
 *  set or not computable (grey) > weather only (its own blue-greys). null = no flags at all. */
export function flagLevel(l: Leg): FlagLevel | null {
  if (l.flag_injury) return 'red'
  if (l.flag_projection) return 'orange'
  if (l.flag_usage || l.flag_defense) return 'yellow'
  const others = [l.flag_short_week, l.flag_blowout, l.team_mismatch].some(Boolean)
    || [l.flag_usage, l.flag_short_week, l.flag_blowout, l.flag_projection].some((f) => f === null)
  if (others) return 'grey'
  return l.flag_weather ? 'weather' : l.flag_weather === null ? 'weatherUnknown' : null
}

const YARDS = ['PASS YDS', 'RUSH YDS', 'REC YDS', 'SCRIM YDS']
const TDS = ['PASS TD', 'ANY TD']

/** Two decimals, or three when two would read the same as the threshold (0.749 vs 0.75). */
const ratio = (x: number | null, threshold: number) =>
  x == null ? '—' : x.toFixed(2) === threshold.toFixed(2) ? x.toFixed(3) : x.toFixed(2)

/** Plain words first, numbers in brackets: "Windy (18 mph) and steady rain (0.15 in/hr), 34°F". Wording only:
 *  the flag thresholds live in the backend config. */
export function conditions(l: Pick<Leg, 'weather_wind' | 'weather_precip' | 'weather_snow' | 'weather_temp'>) {
  const mph = Math.round(l.weather_wind ?? 0)
  const rain = l.weather_precip ?? 0
  const wind = mph < 10 ? 'light wind' : mph < 15 ? 'breezy' : mph < 25 ? 'windy' : 'very windy'
  const sky = l.weather_snow ? 'snow'
    : rain <= 0 ? null
    : `${rain < 0.1 ? 'light rain' : rain <= 0.3 ? 'steady rain' : 'heavy rain'} (${rain.toFixed(2)} in/hr)`
  const temp = Math.round(l.weather_temp ?? 0)
  const words = `${wind} (${mph} mph)${sky ? ` and ${sky}` : ''}, ${temp < 32 ? `freezing (${temp}°F)` : `${temp}°F`}`
  const effects = [
    mph >= 25 ? 'affects all passing and kicking' : mph >= 15 ? 'affects deep passes' : null,
    l.weather_snow || rain >= 0.1 ? 'wet ball' : null,
  ].filter(Boolean).join('; ')
  return { words, effects }
}

// Statz defensive stat -> [defense name, what the value counts]
const DEF_WORDS: Record<string, [string, string]> = {
  opp_yards_per_pass_attempt: ['Pass defense', 'yards per pass attempt allowed'],
  opp_rushing_yards_per_game: ['Run defense', 'rushing yards allowed per game'],
  opp_total_offensive_yards_per_game: ['Total defense', 'total yards allowed per game'],
  opp_total_points_per_game: ['Scoring defense', 'points allowed per game'],
}
const STAT_NAMES: Record<string, string> = {
  'PASS YDS': 'Passing Yards', 'PASS TD': 'Passing TDs', COMP: 'Completions', ATT: 'Pass Attempts', INT: 'Interceptions',
  'RUSH YDS': 'Rushing Yards', CAR: 'Carries', 'REC YDS': 'Receiving Yards', REC: 'Receptions',
  'SCRIM YDS': 'Scrimmage Yards', 'ANY TD': 'Anytime TD',
}

/** The opponent's rank on the leg's defensive stat, one line each (the tooltip adds the team name on top).
 *  null when the leg has no defensive stat (ATT, CAR, INT). Games line left out when unknown. */
export function defenseLines(l: Pick<Leg, 'stat' | 'def_stat' | 'def_rank' | 'def_value' | 'def_avg' | 'def_tied' | 'def_games'>): string[] | null {
  if (!l.def_stat) return null
  const [name, counts] = DEF_WORDS[l.def_stat] ?? [l.def_stat, '']
  if (l.def_games != null && l.def_games < 4) return [`${name}: too early (${l.def_games} game${l.def_games === 1 ? '' : 's'} this season)`]
  if (l.def_rank == null || l.def_value == null || l.def_avg == null) return [`${name}: no ranking from Statz`]
  const diff = l.def_avg - l.def_value
  return [
    `${name} #${l.def_rank} of 32${l.def_tied ? ' (tied)' : ''}`,
    `${l.def_value.toFixed(1)} ${counts}, league avg ${l.def_avg.toFixed(1)} (${Math.abs(diff).toFixed(1)} ${diff >= 0 ? 'better' : 'worse'})`,
    `Used for: ${STAT_NAMES[l.stat] ?? l.stat} (rated on ${name.toLowerCase()})`,
    ...(l.def_games != null ? [`Season to date, ${l.def_games} games`] : []),
    'Info only: does not change edge or p_adj',
  ]
}

const cap = (x: string) => x.charAt(0).toUpperCase() + x.slice(1)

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
  if (l.flag_defense) {
    out.push({ label: 'Tough defense', tone: 'yellow', text: [l.def_name ?? l.opponent, ...(defenseLines(l) ?? [])].join('\n') })
  }
  if (l.flag_short_week) out.push({ label: 'Short week', tone: 'grey', text: `His team plays within ${p.short_days} days of its previous game.` })
  else if (l.flag_short_week === null) out.push({ label: 'Short week unknown', tone: 'grey', text: `The team's previous game date isn't known, so this check can't run.` })
  if (l.flag_blowout) out.push({ label: 'Blowout risk', tone: 'grey', text: `One side's Statz win chance is ${p.blowout}% or more: starters may sit late in the game.` })
  else if (l.flag_blowout === null) out.push({ label: 'Blowout unknown', tone: 'grey', text: `Statz has no win probabilities for this game, so this check can't run.` })
  if (l.flag_weather) {
    const { words, effects } = conditions(l)
    out.push({ label: 'Bad weather', tone: 'weather', text: `${cap(words)}, open-air stadium.${effects ? ` ${cap(effects)}.` : ''}` })
  } else if (l.flag_weather === null) {
    const text = l.weather_roof === 'retractable'
      ? `Retractable roof, which may be closed.${l.weather_wind != null ? ` Outside at kickoff: ${conditions(l).words}.` : ''}`
      : `No kickoff forecast for this stadium${l.weather_error ? ` (${l.weather_error})` : ''}, so this check can't run.`
    out.push({ label: 'Weather?', tone: 'weatherUnknown', text })
  }
  if (l.team_mismatch) out.push({ label: 'Team mismatch', tone: 'grey', text: `Polymarket lists him on ${l.team} but Statz has him on ${l.statz_team}: a trade, or a different player with the same name.` })
  return out
}

export const FLAG_COLOR: Record<FlagLevel, string> = {
  red: 'text-red-400', orange: 'text-orange-400', yellow: 'text-yellow-300', grey: 'text-neutral-400',
  // Tudor's hues (#4C516D, #436B95), lightened to 4.5:1 on neutral-900 and the neutral-800 hover: readable as icon and text
  weather: 'text-[#868CAB]', weatherUnknown: 'text-[#6790BB]',
}
