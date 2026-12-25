import { League, TrackRecord, clock, pct, shortDay, useLeagues } from '../api'
import { useClubs } from '../clubs'

export function Record({ leagues }: { leagues: League[] }) {
  const { data, error } = useLeagues<TrackRecord>(leagues.map((l) => l.id), 'record', 60000)
  const { name, pick } = useClubs()
  const all = Object.values(data)
  if (!all.length) return <p className="panel p-4 text-muted">{error || 'Loading results'}</p>
  const settled = all.reduce((n, r) => n + r.live.settled, 0)
  const right = all.reduce((n, r) => n + Math.round(((r.live.outcome_accuracy ?? 0) * r.live.settled) / 100), 0)
  const waiting = all.reduce((n, r) => n + r.live.pending, 0)
  const off = all.reduce((n, r) => n + (r.live.void ?? 0), 0)
  const picks = all.flatMap((r) => r.live.recent).sort((a, b) => b.kickoff.localeCompare(a.kickoff)).slice(0, 40)
  const past = all[0].all_leagues
  return (
    <>
      <section className="panel p-4">
        <h1 className="text-lg font-semibold">{settled ? `${right} right out of ${settled}` : 'No results yet'}</h1>
        <p className="mt-1 text-muted">Predictions are saved before kick-off and can't be changed after. {waiting} waiting to be played.{off > 0 && ` ${off} called off, not counted.`}</p>
        <p className="mt-3 border-t border-line pt-3">On {past.matches.toLocaleString('en-GB')} past matches the same method got {past.outcome_accuracy}% of results right.{past.market && ` Bookmakers got ${past.market.bookmaker_accuracy}%.`}</p>
      </section>
      {picks.length > 0 && (
        <section className="panel mt-2.5 sm:mt-4">
          <h2 className="panel-title">Latest</h2>
          {picks.map((x) => (
            <div key={x._id} className="row items-center">
              <div className="min-w-0"><div>{name(x.home)} <b className="font-semibold">{x.result?.score ?? 'v'}</b> {name(x.away)}</div><div className="text-sm text-muted">{shortDay(x.kickoff)}. We said {pick(x.pick, x.home, x.away)}, {x.predicted_score} ({pct(x.outcome[x.pick])})</div><div className="text-sm text-muted">Saved {shortDay(x.made_at)}, {clock(x.made_at)}. Kick-off {clock(x.kickoff)}</div></div>
              <span className={!x.result || x.result.void ? 'text-sm text-muted' : x.result.correct ? 'font-semibold' : 'text-live'}>{!x.result ? 'Playing' : x.result.void ? 'Void' : x.result.correct ? 'Right' : 'Wrong'}</span>
            </div>
          ))}
        </section>
      )}
    </>
  )
}
