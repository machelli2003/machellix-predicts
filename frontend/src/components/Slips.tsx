import { Slip, SlipLeg, SlipReport, clock, dayKey, matchLink, pct, shortDay, useApi } from '../api'
import { useClubs } from '../clubs'

const STATE = { open: '', won: 'Won', lost: 'Lost', void: 'Void' }
const mark = (x: SlipLeg) => (!x.result ? '' : x.result.void ? 'Void' : x.result.correct ? 'Right' : 'Wrong')

export function Slips() {
  const { data, error } = useApi<SlipReport>('/slips', 60000)
  const { name, pick } = useClubs()
  if (!data) return <p className="panel p-4 text-muted">{error || 'Loading the slips'}</p>
  const says = (x: SlipLeg) => (x.market === 'over' ? `Over ${x.line} goals` : x.market === 'under' ? `Under ${x.line} goals` : pick(x.market, x.home, x.away))
  const when = (iso: string) => `${dayKey(iso) === dayKey(new Date()) ? 'Today' : shortDay(iso)}, ${clock(iso)}`

  const card = (s: Slip, i: number) => (
    <section key={i} className="panel mb-2.5 sm:mb-4">
      <h3 className="flex items-baseline justify-between border-b border-line px-4 py-2.5 text-sm">
        <span><b className="font-semibold">Slip {i + 1}</b>{STATE[s.state] && <span className={`ml-2 ${s.state === 'lost' ? 'text-live' : s.state === 'won' ? 'font-semibold' : 'text-muted'}`}>{STATE[s.state]}</span>}</span>
        {s.state !== 'void' && <span className="text-muted">Total odds <b className="ml-1 text-base font-semibold text-ink">{s.odds.toFixed(2)}</b></span>}
      </h3>
      {s.legs.map((x) => (
        <a key={x.id} href={matchLink(x.league, x.home, x.away)} className="flex items-center justify-between gap-4 border-b border-line px-4 py-2.5 last:border-0 hover:bg-hover">
          <span className="min-w-0">
            <span className="block font-semibold">{says(x)}</span>
            <span className="block text-sm">{name(x.home)} {x.result?.score ?? 'v'} {name(x.away)}</span>
            <span className="block text-sm text-muted">{when(x.kickoff)}. We say {pct(x.ours)}, bookmaker {pct(x.theirs)}</span>
          </span>
          <span className="shrink-0 text-right">
            <span className="block font-semibold">{x.odds.toFixed(2)}</span>
            {x.result && <span className={`block text-sm ${x.result.correct === false ? 'text-live' : 'text-muted'}`}>{mark(x)}</span>}
          </span>
        </a>
      ))}
    </section>
  )

  return (
    <>
      <section className="panel mb-2.5 p-4 sm:mb-4">
        <h1 className="text-lg font-semibold">Three slips, about 5 odds each</h1>
        <p className="mt-1 text-muted">Picks that both we and the bookmaker rate as likely. They're saved before kick-off and never changed.</p>
        <p className="mt-3 border-t border-line pt-3">{data.settled > 0 && <><b className="font-semibold">{data.won} won out of {data.settled} so far.</b> </>}On past seasons about 18 in 100 slips like these won. At 5 odds you need 20 in 100 to break even, so expect to lose money over time.</p>
      </section>
      {!data.days.length && <p className="panel p-4 text-muted">No slips yet. They show here as soon as the bookmaker has prices for enough matches.</p>}
      {data.days.map((d) => (
        <div key={d.day}>
          <h2 className="px-4 pb-2 pt-3 text-sm font-semibold sm:px-0">{d.day === dayKey(new Date()) ? 'Today' : shortDay(`${d.day}T12:00`)} <span className="font-normal text-muted">saved {shortDay(d.made_at)}, {clock(d.made_at)}</span></h2>
          {d.slips.map(card)}
        </div>
      ))}
    </>
  )
}
