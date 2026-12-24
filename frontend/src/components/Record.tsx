import { League, TrackRecord, pct, useApi } from '../api'
import { useClubs } from '../clubs'

const Stat = ({ label, value, note }: { label: string; value: string; note?: string }) => (
  <div><div className="wide text-2xl sm:text-3xl">{value}</div><div className="text-sm">{label}</div>{note && <div className="text-xs text-muted">{note}</div>}</div>
)

export function Record({ league }: { league: League }) {
  const { data, error } = useApi<TrackRecord>(`/${league.id}/record`, 60000)
  const { name, pick } = useClubs()
  if (error && !data) return <p className="text-accent">{error}</p>
  if (!data) return <p className="text-muted">Loading the track record</p>
  const { live, backtest: b, all_leagues: all } = data
  const val = (n: number | null) => (n === null ? '-' : `${n}%`)
  return (
    <div className="mx-auto max-w-3xl space-y-12">
      <section >
        <h2 className="text-xl font-bold">Live picks</h2>
        <p className="mt-1 text-sm text-muted">Saved before kickoff, locked, then settled from the real score. {live.pending} waiting for a result.</p>
        {live.settled > 0
          ? <div className="mt-4 grid grid-cols-2 gap-5 sm:grid-cols-4"><Stat label="Right result" value={val(live.outcome_accuracy)} note={`${live.settled} settled`} /><Stat label="Over/under 2.5" value={val(live.over_2_5_accuracy)} /><Stat label="Both teams score" value={val(live.btts_accuracy)} /><Stat label="Exact scores" value={String(live.exact_scores)} /></div>
          : <p className="mt-3 text-sm">No settled picks yet. They appear here after the first matches finish.</p>}
        <div className="mt-4">{live.recent.map((x) => (
          <div key={x._id} className="grid grid-cols-[1fr_auto] gap-3 border-t border-line py-2.5 text-sm">
            <div><div className="font-medium">{name(x.home)} v {name(x.away)}</div><div className="text-muted">Picked {pick(x.pick, x.home, x.away)} at {pct(x.outcome[x.pick])}, score {x.predicted_score}</div></div>
            <div className={`text-right font-semibold ${!x.result ? 'text-muted' : x.result.correct ? '' : 'text-accent'}`}>{x.result ? <>{x.result.score}<div>{x.result.correct ? 'Right' : 'Wrong'}</div></> : 'Locked'}</div>
          </div>
        ))}</div>
      </section>

      <section >
        <h2 className="text-xl font-bold">Backtest: {league.name}</h2>
        <p className="mt-1 text-sm text-muted">{b.matches} matches from {b.from} to {b.to}, each predicted using only earlier results.</p>
        <div className="mt-4 grid grid-cols-2 gap-5 sm:grid-cols-4">
          <Stat label="Right result" value={`${b.outcome_accuracy}%`} note={`Always picking home: ${b.always_home_accuracy}%`} />
          <Stat label="Over/under 2.5" value={`${b.over_2_5_accuracy}%`} /><Stat label="Both teams score" value={`${b.btts_accuracy}%`} />
          <Stat label="Log loss" value={b.log_loss.toFixed(3)} note={`Lower is better. Baseline ${b.baseline_log_loss.toFixed(3)}`} />
        </div>
        {b.market && <p className="mt-4 max-w-prose text-sm">Bookmakers picked the right result {b.market.bookmaker_accuracy}% of the time on these matches, with a log loss of {b.market.bookmaker_log_loss.toFixed(3)}.{b.market.value_bet_roi !== null && ` Betting one unit wherever the model saw 5% value (${b.market.value_bets} bets) would have returned ${b.market.value_bet_roi > 0 ? '+' : ''}${b.market.value_bet_roi}%.`}</p>}
      </section>

      <section >
        <h2 className="text-xl font-bold">Do the percentages mean what they say?</h2>
        <p className="mt-1 text-sm text-muted">All leagues, {all.matches} matches. When the model gives its pick 60-75%, it should win about that often.</p>
        <table className="mt-4 w-full max-w-xl text-sm">
          <thead><tr><th className="text-left">Pick's chance</th><th className="num">Matches</th><th className="num">Predicted</th><th className="num">Happened</th></tr></thead>
          <tbody>{all.calibration.map((c) => <tr key={c.band} className="border-t border-line"><td className="py-2">{c.band}</td><td className="num">{c.matches}</td><td className="num">{c.predicted}%</td><td className="num font-semibold">{c.actual}%</td></tr>)}</tbody>
        </table>
      </section>
    </div>
  )
}
