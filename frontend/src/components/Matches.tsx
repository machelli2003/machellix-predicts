import { FormEvent, useEffect, useRef, useState } from 'react'
import { League, Match, Prediction, TableRow, clock, day, pct, predict, useApi } from '../api'
import { useClubs } from '../clubs'
import { MatchDetail } from './MatchDetail'
import { Fold } from './Fold'

type Target = { home: string; away: string; line: number; liveId?: string }

export function Matches({ league }: { league: League }) {
  const { data: matches, error } = useApi<Match[]>(`/${league.id}/matches`, 60000)
  const { data: table } = useApi<TableRow[]>(`/${league.id}/table`)
  const { name, pick } = useClubs()
  const [target, setTarget] = useState<Target | null>(null)
  const [result, setResult] = useState<Prediction | null>(null)
  const [problem, setProblem] = useState('')
  const [form, setForm] = useState({ home: '', away: '', line: 2.5 })
  const [open, setOpen] = useState(false)           // phones only: the match fills the screen
  const [more, setMore] = useState(false)
  const listScroll = useRef(0)

  const live = matches?.filter((m) => m.state === 'in') ?? []
  const next = matches?.filter((m) => m.state === 'pre') ?? []
  const done = matches?.filter((m) => m.state === 'post').reverse() ?? []
  const liveMatch = target?.liveId ? live.find((m) => m.id === target.liveId) : undefined
  const liveKey = liveMatch && [liveMatch.minute, liveMatch.home_goals, liveMatch.away_goals, liveMatch.home_reds, liveMatch.away_reds].join()

  // On a computer, show the first live or upcoming match straight away
  useEffect(() => {
    const first = live[0] ?? next[0]
    if (!target && first) setTarget({ home: first.home, away: first.away, line: 2.5, liveId: live[0]?.id })
  }, [matches])

  // Re-run when the target changes, and as a live match moves on
  useEffect(() => {
    if (!target) return
    let on = true
    predict(league.id, target.home, target.away, target.line, liveMatch)
      .then((r) => { if (on) { setResult(r); setProblem('') } })
      .catch((e: Error) => { if (on) { setResult(null); setProblem(e.message) } })
    return () => { on = false }
  }, [target, liveKey])

  // The phone's own back button closes the match
  useEffect(() => {
    const back = () => setOpen(false)
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [])
  const wasOpen = useRef(false)
  useEffect(() => {
    if (open !== wasOpen.current && window.innerWidth < 1024) window.scrollTo(0, open ? 0 : listScroll.current)
    wasOpen.current = open
  }, [open])

  const show = (t: Target) => {
    if (t.home !== target?.home || t.away !== target?.away) setResult(null)
    setTarget(t)
    if (window.innerWidth < 1024 && !open) {
      listScroll.current = window.scrollY
      history.pushState({ match: true }, '')
      setOpen(true)
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); show(form) }
  const teams = table?.map((r) => r.team).sort((a, b) => name(a).localeCompare(name(b))) ?? []

  const row = (m: Match) => {
    const chosen = target?.home === m.home && target?.away === m.away
    const c = m.prediction
    return (
      <button key={m.id} onClick={() => show({ home: m.home, away: m.away, line: 2.5, liveId: m.state === 'in' ? m.id : undefined })}
        className={`grid w-full grid-cols-[1fr_auto] items-center gap-3 rounded-md px-3 py-3 text-left hover:bg-raised ${chosen ? 'lg:bg-raised' : ''}`}>
        <span>
          <span className="block font-semibold">{name(m.home)} v {name(m.away)}</span>
          {c && <span className="block text-sm text-muted">{pick(c.pick, m.home, m.away)}, {pct(c.outcome[c.pick])}</span>}
        </span>
        {m.state === 'in'
          ? <span className="text-right"><span className="block font-bold tabular-nums">{m.home_goals}-{m.away_goals}</span><span className="block text-sm text-accent">{m.minute}'</span></span>
          : <span className="text-sm tabular-nums text-muted">{clock(m.kickoff)}</span>}
      </button>
    )
  }

  const allDays = [...new Set(next.map((m) => day(m.kickoff)))]
  const days = more ? allDays : allDays.slice(0, 2)
  return (
    <div className="items-start gap-14 lg:grid lg:grid-cols-[320px_1fr]">
      <div className={`space-y-8 lg:block ${open ? 'hidden' : ''}`}>
        <section className="-mx-3 space-y-5">
          {live.length > 0 && <div><h2 className="px-3 pb-1 text-sm font-semibold text-accent">Live now</h2>{live.map(row)}</div>}
          {days.map((d) => <div key={d}><h2 className="px-3 pb-1 text-sm text-muted">{d}</h2>{next.filter((m) => day(m.kickoff) === d).map(row)}</div>)}
          {allDays.length > 2 && !more && <button onClick={() => setMore(true)} className="px-3 py-2 text-sm font-semibold text-accent">Show more days</button>}
          {!matches && !error && <p className="px-3 text-muted">Loading matches</p>}
          {error && !matches && <p className="px-3 text-accent">{error}</p>}
          {matches && !live.length && !next.length && <p className="px-3 text-muted">No fixtures found for the next two weeks. You can still predict any two teams below.</p>}
        </section>

        <div><Fold title="Predict any match"><form onSubmit={submit} className="space-y-3">
          {(['home', 'away'] as const).map((s) => (
            <label key={s} className="block text-sm text-muted">{s === 'home' ? 'Home team' : 'Away team'}
              <select required className="field mt-1" value={form[s]} onChange={(e) => setForm({ ...form, [s]: e.target.value })}>
                <option value="">Choose a team</option>
                {teams.filter((t) => t !== form[s === 'home' ? 'away' : 'home']).map((t) => <option key={t} value={t}>{name(t)}</option>)}
              </select>
            </label>
          ))}
          <label className="block text-sm text-muted">Goals line
            <select className="field mt-1" value={form.line} onChange={(e) => setForm({ ...form, line: +e.target.value })}>
              {[0.5, 1.5, 2.5, 3.5, 4.5].map((l) => <option key={l}>{l}</option>)}
            </select>
          </label>
          <button className="w-full rounded-md bg-orange py-3 font-bold text-navy hover:brightness-105">Predict match</button>
        </form></Fold>

        {done.length > 0 && (
          <Fold title="Latest results">
            {done.slice(0, 10).map((m) => <div key={m.id} className="flex justify-between py-1.5 text-sm"><span>{name(m.home)} v {name(m.away)}</span><span className="num font-semibold">{m.home_goals}-{m.away_goals}</span></div>)}
          </Fold>
        )}
        </div>
      </div>

      <div className={`lg:block ${open ? '' : 'hidden'}`}>
        <button onClick={() => history.back()} className="mb-4 rounded-md border border-line px-4 py-2.5 font-semibold lg:hidden">Back to matches</button>
        {problem && <p className="text-accent">{problem}</p>}
        {result ? <MatchDetail p={result} /> : !problem && <p className="text-muted">{target ? 'Working out the prediction' : 'Choose a match to see the full prediction.'}</p>}
      </div>
    </div>
  )
}
