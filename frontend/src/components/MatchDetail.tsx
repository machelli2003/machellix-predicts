import { Prediction, TeamFacts, clock, day, pct } from '../api'
import { Shirt, useClubs } from '../clubs'
import { Confidence } from './Confidence'
import { Fold } from './Fold'
import { OutcomeBar } from './OutcomeBar'

const TONE = { W: 'bg-navy text-cream ring-1 ring-muted/60', D: 'bg-raised text-ink ring-1 ring-muted/60', L: 'bg-orange text-navy' }

function Form({ team, f }: { team: string; f: TeamFacts }) {
  const { name } = useClubs()
  const stats: [string, number | null][] = [['Scored per game', f.scored], ['Conceded per game', f.conceded], ['Estimated xG per game', f.xg], ['Estimated xG against', f.xg_against]]
  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <h4 className="font-semibold">{name(team)}</h4>
        <div className="flex gap-1">
          {f.form.map((g) => (
            <span key={g.date} title={`${g.venue === 'H' ? 'Home to' : 'Away at'} ${name(g.opponent)}, ${g.score}`}
              className={`grid h-6 w-6 place-items-center rounded-sm text-xs font-bold ${TONE[g.result]}`}>{g.result}</span>
          ))}
        </div>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-y-1.5 text-sm">
        {stats.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="num">{v === null ? 'n/a' : v.toFixed(1)}</dd></div>)}
      </dl>
    </div>
  )
}

export function MatchDetail({ p }: { p: Prediction }) {
  const { name, pick, kits } = useClubs()
  const home = name(p.home), away = name(p.away), kit = kits(p.home, p.away)
  const outcomes = [['home_win', home], ['draw', 'Draw'], ['away_win', away]] as const
  const rows: [string, number][] = [
    [`Over ${p.goals.line} goals`, p.goals.over], [`Under ${p.goals.line} goals`, p.goals.under],
    ['Both teams score', p.btts.yes], [`${home} or draw`, p.double_chance.home_or_draw],
    [`${away} or draw`, p.double_chance.away_or_draw], [`${home} clean sheet`, p.clean_sheet.home],
    [`${away} clean sheet`, p.clean_sheet.away],
  ]
  const side = (s: 'home' | 'away') => (
    <div className="flex min-w-0 flex-col items-center gap-2 text-center">
      <Shirt colours={kit[s]} className="h-12 w-12 sm:h-16 sm:w-16" />
      <h2 className="font-bold leading-tight sm:text-xl">{s === 'home' ? home : away}</h2>
    </div>
  )
  return (
    <article className="mx-auto max-w-2xl">
      <p className="text-center text-sm text-muted">
        {p.live ? <span className="font-semibold text-accent">Live, {p.live.minute} min</span>
          : p.kickoff ? `${day(p.kickoff)}, ${clock(p.kickoff)}` : 'Not a scheduled fixture'}
      </p>
      <div className="mt-5 grid grid-cols-[1fr_auto_1fr] items-center gap-3 sm:gap-8">
        {side('home')}
        <div className="text-center">
          <div className="wide whitespace-nowrap text-5xl sm:text-6xl">{p.live ? `${p.live.home_goals}-${p.live.away_goals}` : p.predicted_score}</div>
          <div className="mt-1 text-sm text-muted">{p.live ? `Predicted final ${p.predicted_score}` : 'Predicted score'}</div>
        </div>
        {side('away')}
      </div>

      <OutcomeBar outcome={p.outcome} home={p.home} away={p.away} className="mt-9 h-2.5" />
      <div className="mt-2 grid grid-cols-3">
        {outcomes.map(([k, label], i) => (
          <div key={k} className={`${i === 1 ? 'text-center' : i === 2 ? 'text-right' : ''} ${k === p.pick ? '' : 'text-muted'}`}>
            <span className="text-xl font-bold tabular-nums">{pct(p.outcome[k])}</span>
            <div className="text-sm">{label}</div>
          </div>
        ))}
      </div>

      <div className="mt-8 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <p className="text-xl font-bold">{pick(p.pick, p.home, p.away)}</p>
        <p className="text-sm"><Confidence level={p.confidence} /></p>
      </div>
      <p className="mt-2 leading-relaxed text-muted">{p.analysis.summary}</p>

      <div className="mt-8">
        {!p.live && <Fold title="Full preview"><p className="leading-relaxed">{p.analysis.text}</p></Fold>}
        <Fold title="Goals and other markets">
          <dl className="grid grid-cols-[1fr_auto] gap-y-2 text-sm">
            {rows.map(([k, v]) => <div key={k} className="contents"><dt>{k}</dt><dd className="num font-semibold">{pct(v)}</dd></div>)}
          </dl>
        </Fold>
        <Fold title={p.live ? 'Likeliest final scores' : 'Likeliest scores'}>
          {p.top_scores.map((s) => <div key={s.score} className="flex justify-between py-1 text-sm"><span className="font-semibold tabular-nums">{s.score}</span><span className="num">{s.probability.toFixed(1)}%</span></div>)}
        </Fold>
        <Fold title="Form">
          <div className="grid gap-8 md:grid-cols-2 md:gap-10"><Form team={p.home} f={p.teams.home} /><Form team={p.away} f={p.teams.away} /></div>
        </Fold>
        {p.head_to_head.matches > 0 && (
          <Fold title="Recent meetings">
            {p.head_to_head.recent.map((m) => (
              <div key={m.date} className="flex justify-between gap-3 py-1 text-sm">
                <span>{name(m.home)} <b className="tabular-nums">{m.score}</b> {name(m.away)}</span>
                <span className="text-muted">{new Date(m.date).toLocaleDateString([], { month: 'short', year: 'numeric' })}</span>
              </div>
            ))}
          </Fold>
        )}
        {p.market && (
          <Fold title="Compare with the bookmaker">
            <table className="w-full text-sm">
              <thead><tr><th className="pb-1 text-left">Result</th><th className="num">Us</th><th className="num">{p.market.provider}</th></tr></thead>
              <tbody>{outcomes.map(([k, label], i) => (
                <tr key={k}><td className="py-1">{label}</td><td className="num">{pct(p.outcome[k])}</td><td className="num">{pct(p.market!.implied[(['home', 'draw', 'away'] as const)[i]])}</td></tr>
              ))}</tbody>
            </table>
            <p className="mt-3 text-sm text-muted">When they disagree with us, they have usually been closer: they know about injuries and line-ups, and our model doesn't.</p>
          </Fold>
        )}
      </div>
    </article>
  )
}
