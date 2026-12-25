import { useEffect, useState } from 'react'

export type Side = 'home_win' | 'draw' | 'away_win'
export type Outcome = Record<Side, number>
export interface Club { name: string; colours: [string, string] }
export interface League { id: string; name: string; country: string; teams: number; top: number; releg: number; clubs: Record<string, Club> }
export interface Odds { provider: string; implied: Record<'home' | 'draw' | 'away', number>; decimal: Record<'home' | 'draw' | 'away', number> }
export interface Match {
  id: string; kickoff: string; home: string; away: string; state: 'pre' | 'in' | 'post' | 'off'; status: string
  minute: number; home_goals: number; away_goals: number; home_reds: number; away_reds: number
  prediction?: { outcome: Outcome; pick: Side; confidence: string; predicted_score: string }
}
export interface TeamFacts {
  form: { result: 'W' | 'D' | 'L'; score: string; opponent: string; venue: string; date: string }[]
  scored: number | null; conceded: number | null; xg: number | null; xg_against: number | null
}
export interface Prediction {
  league: string; home: string; away: string; kickoff: string | null; venue: string | null; market: Odds | null
  live: { minute: number; home_goals: number; away_goals: number } | null
  expected_goals: { home: number; away: number; total: number }
  outcome: Outcome; pick: Side; confidence: string; predicted_score: string
  top_scores: { score: string; probability: number }[]
  goals: { line: number; over: number; under: number; overs: Record<string, number> }
  btts: { yes: number; no: number }
  double_chance: { home_or_draw: number; away_or_draw: number; home_or_away: number }
  clean_sheet: { home: number; away: number }
  teams: { home: TeamFacts; away: TeamFacts }
  head_to_head: { matches: number; recent: { date: string; home: string; away: string; score: string }[] }
  analysis: { headline: string; summary: string; text: string; verdict: string }
}
export interface TableRow { position: number; team: string; played: number; wins: number; draws: number; losses: number; goal_difference: number; points: number }
export interface SeasonRow { team: string; points_now: number; expected_points: number; title: number; top: number; relegation: number }
export interface Season { season: string; results_to: string; teams: SeasonRow[] }
export interface Score {
  matches: number; from: string; to: string; outcome_accuracy: number; always_home_accuracy: number
  over_2_5_accuracy: number; btts_accuracy: number; log_loss: number; baseline_log_loss: number
  calibration: { band: string; matches: number; predicted: number; actual: number }[]
  market: null | { matches: number; model_log_loss: number; bookmaker_log_loss: number; bookmaker_accuracy: number; value_bets: number; value_bet_roi: number | null }
}
/** A match that was called off has void instead of a score. */
export interface Result { score?: string; correct?: boolean; void?: boolean }
export interface SavedPick {
  _id: string; home: string; away: string; kickoff: string; made_at: string; pick: Side; outcome: Outcome; predicted_score: string
  result: null | Result
}
export interface TrackRecord {
  live: { settled: number; pending: number; void: number; outcome_accuracy: number | null; over_2_5_accuracy: number | null; btts_accuracy: number | null; exact_scores: number; recent: SavedPick[] }
  backtest: Score; all_leagues: Score
}

type Market = Side | 'home_or_draw' | 'away_or_draw' | 'home_or_away' | 'over' | 'under' | 'btts'
/** first is our own prediction when it was too risky and a safer version was used instead. */
export interface SlipLeg {
  league: string; id: string; home: string; away: string; kickoff: string
  market: Market
  first?: null | { market: Market; line: number | null; ours: number }
  line: number | null; odds: number; about?: boolean; ours: number; theirs: number
  result: null | Result
}
export interface Slip { state: 'open' | 'won' | 'lost' | 'void'; odds: number; chance: number; legs: SlipLeg[] }
export interface SlipReport { won: number; settled: number; days: { day: string; made_at: string; slips: Slip[] }[] }

// On Vercel, VITE_API_URL is the Render address. It works with or without /api on the end.
const BASE = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '').replace(/\/api$/, '') + '/api'

async function call<T>(path: string, body?: object): Promise<T> {
  let r: Response
  try {
    r = await fetch(BASE + path, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.")
  }
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Request failed (${r.status})`)
  return data
}

export const get = <T,>(path: string) => call<T>(path)
export const predict = (league: string, home: string, away: string, line: number, live?: Match) =>
  live
    ? call<Prediction>('/predict-live', { league, home, away, line, minute: live.minute, home_goals: live.home_goals, away_goals: live.away_goals, home_reds: live.home_reds, away_reds: live.away_reds })
    : call<Prediction>('/predict', { league, home, away, line })

export const sendFeedback = (message: string, name: string, page: string) => call('/feedback', { message, name, page })

/** Load a path and optionally refresh it. Until the first answer arrives it retries every few seconds,
 *  because a sleeping server can take a minute to wake. Keeps showing the last data while refreshing. */
export function useApi<T>(path: string, everyMs = 0) {
  const [state, set] = useState<{ path: string; data: T | null; error: string }>({ path, data: null, error: '' })
  useEffect(() => {
    let on = true, loaded = false, timer = 0
    const load = async () => {
      try {
        const data = await get<T>(path)
        if (!on) return
        loaded = true
        set({ path, data, error: '' })
      } catch (e) {
        if (!on) return
        set((s) => ({ path, data: s.path === path ? s.data : null, error: (e as Error).message }))
      }
      const wait = loaded ? everyMs : 4000
      if (wait) timer = window.setTimeout(load, wait)
    }
    load()
    return () => { on = false; clearTimeout(timer) }
  }, [path, everyMs])
  return state.path === path ? state : { path, data: null, error: '' }
}

export const pct = (n: number) => `${Math.round(n)}%`
export const clock = (iso: string) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
export const longDay = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
export const shortDay = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
/** Local calendar day, e.g. 2026-12-26 */
export const dayKey = (d: string | Date) => new Date(d).toLocaleDateString('en-CA')
export const matchLink = (league: string, home: string, away: string) => `#/match/${league}/${encodeURIComponent(home)}/${encodeURIComponent(away)}`

/** The same path for every league. Leagues appear as they arrive; one that fails keeps its last answer. */
export function useLeagues<T>(ids: string[], page: string, everyMs = 0) {
  const [data, setData] = useState<Record<string, T>>({})
  const [error, setError] = useState('')
  const key = ids.join()
  useEffect(() => {
    let on = true
    const load = () => ids.forEach((id) => get<T>(`/${id}/${page}`)
      .then((d) => { if (on) { setData((s) => ({ ...s, [id]: d })); setError('') } })
      .catch((e: Error) => { if (on) setError(e.message) }))
    load()
    const t = everyMs ? setInterval(load, everyMs) : 0
    return () => { on = false; clearInterval(t) }
  }, [key, page, everyMs])
  return { data, error }
}
