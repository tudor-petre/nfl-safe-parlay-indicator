// Tough-defense wording and flag colour. Run: npm test (Node's own runner, types stripped; no extra deps).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Leg, Params } from '../src/api.ts'
import { defenseLines, flagExplanations, flagLevel } from '../src/flags.ts'

const P = { proj_yds: 10, proj_td: 0, proj_count: 1, usage_ratio: 0.75, short_days: 4, blowout: 80 } as Params
const leg = (o: Partial<Leg>): Leg => ({
  player: 'X', team: 'SF', opponent: 'LAR', stat: 'REC YDS', line: 40, injury: 'Healthy', injury_reserve: false,
  injury_note: '', usage_ratio: 1, projection: 60, flag_injury: false, flag_projection: false, flag_usage: false,
  flag_short_week: false, flag_blowout: false, flag_weather: false, team_mismatch: false, statz_team: 'SF',
  flag_defense: true, def_stat: 'opp_yards_per_pass_attempt', def_rank: 4, def_value: 6.5, def_avg: 7.2,
  def_tied: true, def_games: 13, def_name: 'Los Angeles Rams', ...o,
} as Leg)

test('pass defense: the exact tooltip block, tied', () => {
  const x = flagExplanations(leg({}), P).find((e) => e.label === 'Tough defense')!
  assert.equal(`${x.label}: ${x.text}`, [
    'Tough defense: Los Angeles Rams',
    'Pass defense #4 of 32 (tied)',
    '6.5 yards per pass attempt allowed, league avg 7.2 (0.7 better)',
    'Used for: Receiving Yards (rated on pass defense)',
    'Season to date, 13 games',
    'Info only: does not change edge or p_adj',
  ].join('\n'))
})

test('run defense, not tied, games unknown: no games line', () => {
  assert.deepEqual(defenseLines(leg({ stat: 'RUSH YDS', def_stat: 'opp_rushing_yards_per_game', def_rank: 2, def_value: 82,
    def_avg: 115.04, def_tied: false, def_games: null })), [
    'Run defense #2 of 32',
    '82.0 rushing yards allowed per game, league avg 115.0 (33.0 better)',
    'Used for: Rushing Yards (rated on run defense)',
    'Info only: does not change edge or p_adj',
  ])
})

test('total defense', () => {
  assert.deepEqual(defenseLines(leg({ stat: 'SCRIM YDS', def_stat: 'opp_total_offensive_yards_per_game', def_rank: 1,
    def_value: 280.25, def_avg: 330, def_tied: false, def_games: 12 })), [
    'Total defense #1 of 32',
    '280.3 total yards allowed per game, league avg 330.0 (49.8 better)',
    'Used for: Scrimmage Yards (rated on total defense)',
    'Season to date, 12 games',
    'Info only: does not change edge or p_adj',
  ])
})

test('scoring defense, tied', () => {
  assert.deepEqual(defenseLines(leg({ stat: 'ANY TD', def_stat: 'opp_total_points_per_game', def_rank: 5,
    def_value: 18.1, def_avg: 22.4, def_tied: true, def_games: 13 }))?.slice(0, 3), [
    'Scoring defense #5 of 32 (tied)',
    '18.1 points allowed per game, league avg 22.4 (4.3 better)',
    'Used for: Anytime TD (rated on scoring defense)',
  ])
})

test('no defensive stat (ATT): no lines; too early: one line', () => {
  assert.equal(defenseLines(leg({ stat: 'ATT', def_stat: null })), null)
  assert.deepEqual(defenseLines(leg({ def_games: 3 })), ['Pass defense: too early (3 games this season)'])
})

test('usage + tough defense: yellow, both labels', () => {
  const l = leg({ flag_usage: true })
  assert.equal(flagLevel(l), 'yellow')
  assert.deepEqual(flagExplanations(l, P).map((e) => e.label), ['Usage dropping', 'Tough defense'])
})

test('injury + tough defense: red, both labels', () => {
  const l = leg({ flag_injury: true, injury: 'Questionable' })
  assert.equal(flagLevel(l), 'red')
  assert.deepEqual(flagExplanations(l, P).map((e) => e.label), ['Injury', 'Tough defense'])
})

test('tough defense alone is yellow, not grey', () => {
  assert.equal(flagLevel(leg({})), 'yellow')
  assert.equal(flagLevel(leg({ flag_defense: false })), null)
})
