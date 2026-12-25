import { useEffect, useState } from 'react'
import { ChevronLeft } from 'lucide-react'
import { League, Match, Prediction, TeamFacts, clock, longDay, pct, predict, useApi } from '../api'
import { Disc, useClubs } from '../clubs'

const VIEWS = ['Prediction', 'Goals', 'Form'] as const
const MARK = { W: 'bg-navy text-white', D: 'bg-line text-ink', L: 'bg-orange text-navy' }

const Rows = ({ title, rows }: { title: string; rows: [string, string][] }) => (
  <section className="panel mt-2.5 sm:mt-4">
    <h2 className="panel-title">{title}</h2>
    <dl>{rows.map(([k, v]) => <div key={k} className="row"><dt>{k}</dt><dd className="whitespace-nowrap font-semibold">{v}</dd></div>)}</dl>
  </section>
)

function Form({ team, f }: { team: string; f: TeamFacts }) {
  const { name } = useClubs()
  return (
    <section className="panel mt-2.5 sm:mt-4">
      <h2 className="panel-title flex items-center gap-2.5"><Disc id={team} />{name(team)}, last five</h2>
      {[...f.form].reverse().map((g) => (
        <div key={g.date} className="flex items-center gap-3 border-b border-line px-4 py-2 last:border-0">
          <span className={`grid h-6 w-6 place-items-center text-xs font-bold ${MARK[g.result]}`}>{g.result}</span>
          <span className="w-9 font-semibold">{g.score}</span>
          <span>{name(g.opponent)}</span><span className="ml-auto text-sm text-muted">{g.venue === 'H' ? 'Home' : 'Away'}</span>
        </div>
      ))}
    </section>
  )
}

export function MatchDetail({ league, home, away }: { league: League; home: string; away: string }) {
  const { data: matches } = useApi<Match[]>(`/${league.id}/matches`, 60000)
  const { name, pick } = useClubs()
  const [p, setP] = useState<Prediction | null>(null)
  const [problem, setProblem] = useState('')
  const [view, setView] = useState<(typeof VIEWS)[number]>('Prediction')
  const match = matches?.find((m) => m.home === home && m.away === away && m.state !== 'off')
  const live = match?.state === 'in' ? match : undefined
  const done = match?.state === 'post' ? match : undefined
  const moment = live && [live.minute, live.home_goals, live.away_goals, live.home_reds, live.away_reds].join()

  useEffect(() => { window.scrollTo(0, 0) }, [])
  useEffect(() => {
    let on = true
    predict(league.id, home, away, 2.5, live)
      .then((r) => { if (on) { setP(r); setProblem('') } })
      .catch((e: Error) => { if (on) setProblem(e.message) })
    return () => { on = false }
  }, [moment])

  const top = (
    <div className="flex items-center border-b border-line px-2 py-1.5 text-sm">
      <a href="#/" className="flex items-center gap-1 py-1.5 pr-3 hover:underline"><ChevronLeft size={18} />Matches</a>
      <a href={`#/tables/${league.id}`} className="ml-auto px-2 py-1.5 text-muted hover:underline">{league.name}</a>
    </div>
  )
  if (!p) return <div className="panel">{top}<p className="p-4 text-muted">{problem || 'Loading'}</p></div>

  const score = live ?? done
  const outcomes = [['home_win', name(home)], ['draw', 'Draw'], ['away_win', name(away)]] as const
  const team = (id: string) => <div className="flex min-w-0 flex-col items-center gap-2.5 text-center"><Disc id={id} size={44} /><span className="font-semibold leading-tight">{name(id)}</span></div>
  return (
    <article>
      <div className="panel">
        {top}
        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-3 py-6 sm:gap-8">
          {team(home)}
          <div className="min-w-[5.5rem] text-center">
            {score ? (
              <>
                <div className="text-4xl font-bold">{score.home_goals} - {score.away_goals}</div>
                <div className={`mt-1 text-sm ${live ? 'font-semibold text-live' : 'text-muted'}`}>{live ? `${live.minute} min` : 'Full time'}</div>
              </>
            ) : p.kickoff ? <><div className="text-3xl font-bold">{clock(p.kickoff)}</div><div className="mt-1 text-sm text-muted">{longDay(p.kickoff)}</div></> : <div className="text-lg text-muted">v</div>}
          </div>
          {team(away)}
        </div>
        <div role="tablist" aria-label="Match" className="flex border-t border-line">
          {VIEWS.map((v) => <button key={v} role="tab" aria-selected={view === v} onClick={() => setView(v)} className={`flex-1 border-b-[3px] py-2.5 text-sm ${view === v ? 'border-orange font-semibold' : 'border-transparent text-muted hover:text-ink'}`}>{v}</button>)}
        </div>
      </div>

      {view === 'Prediction' && (
        <section className="panel mt-2.5 p-4 sm:mt-4">
          <h2 className="text-lg font-semibold">{pick(p.pick, home, away)}, {p.predicted_score}</h2>
          <p className="text-sm text-muted">{p.confidence} confidence{live ? ', updated as they play' : ''}</p>
          <div className="mt-4 space-y-3">
            {outcomes.map(([s, label]) => (
              <div key={s} className={p.pick === s ? '' : 'text-muted'}>
                <div className="flex justify-between"><span>{label}</span><span className="font-semibold">{pct(p.outcome[s])}</span></div>
                <div className="mt-1 h-1.5 bg-line"><div className={`h-full ${p.pick === s ? 'bg-orange' : 'bg-muted/60'}`} style={{ width: `${p.outcome[s]}%` }} /></div>
              </div>
            ))}
          </div>
          <p className="mt-5 border-t border-line pt-4 leading-relaxed">{p.analysis.text}</p>
          {p.market && <p className="mt-3 text-sm text-muted">The bookmaker says {pct(p.market.implied.home)} {name(home)}, {pct(p.market.implied.draw)} draw, {pct(p.market.implied.away)} {name(away)}.</p>}
        </section>
      )}
      {view === 'Goals' && (
        <>
          <Rows title="Goals" rows={[['Over 1.5', pct(p.goals.overs['1.5'])], ['Over 2.5', pct(p.goals.overs['2.5'])], ['Over 3.5', pct(p.goals.overs['3.5'])], ['Both teams score', pct(p.btts.yes)], [`${name(home)} clean sheet`, pct(p.clean_sheet.home)], [`${name(away)} clean sheet`, pct(p.clean_sheet.away)]]} />
          <Rows title={live ? 'Likely final scores' : 'Likely scores'} rows={p.top_scores.map((s) => [s.score, `${s.probability.toFixed(1)}%`])} />
        </>
      )}
      {view === 'Form' && (
        <>
          <Form team={home} f={p.teams.home} /><Form team={away} f={p.teams.away} />
          {p.head_to_head.matches > 0 && <Rows title="Last meetings" rows={p.head_to_head.recent.map((m) => [`${name(m.home)} v ${name(m.away)}, ${new Date(m.date).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })}`, m.score])} />}
        </>
      )}
    </article>
  )
}
