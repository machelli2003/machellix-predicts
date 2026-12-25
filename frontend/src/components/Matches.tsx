import { useEffect, useRef } from 'react'
import { League, Match, TrackRecord, clock, dayKey, matchLink, pct, shortDay, useLeagues } from '../api'
import { Disc, useClubs } from '../clubs'

let scroll = 0          // where the list was when a match was opened

export function Matches({ leagues, date, onDate }: { leagues: League[]; date: string; onDate: (d: string) => void }) {
  const ids = leagues.map((l) => l.id)
  const { data, error } = useLeagues<Match[]>(ids, 'matches', 60000)
  const { data: records } = useLeagues<TrackRecord>(ids, 'record')
  const { name } = useClubs()
  const strip = useRef<HTMLDivElement>(null)

  const every = Object.values(data).flat()
  const today = dayKey(new Date())
  const dates = [...new Set([today, ...every.map((m) => dayKey(m.kickoff))])].sort()
  const loaded = Object.keys(data).length === ids.length
  const next = every.some((m) => m.state === 'in' || (m.state !== 'off' && dayKey(m.kickoff) === today)) ? today : dates.find((d) => d > today) ?? today
  const shown = date || (loaded || error ? next : '')
  const label = (d: string) => (d === today ? 'Today' : shortDay(`${d}T12:00`))

  // Keep the chosen day in the middle of the strip
  useEffect(() => {
    const box = strip.current, on = box?.querySelector<HTMLElement>('[aria-pressed=true]')
    if (box && on) box.scrollLeft = on.offsetLeft - (box.clientWidth - on.clientWidth) / 2
  }, [shown, dates.length])

  useEffect(() => { if (loaded && scroll) { window.scrollTo(0, scroll); scroll = 0 } }, [loaded])

  const row = (l: League, m: Match) => {
    const live = m.state === 'in', off = m.state === 'off', done = m.state === 'post', p = m.prediction
    const saved = done ? records[l.id]?.live.recent.find((x) => x._id === `${l.id}-${m.id}`) : undefined
    const pick = p?.pick ?? saved?.pick
    const side = (id: string, mine: boolean, goals: number) => (
      <span className="flex items-center gap-2.5">
        <Disc id={id} />
        <span className={`min-w-0 flex-1 truncate ${mine ? 'font-semibold' : ''}`}>{name(id)}</span>
        {(live || done) && <span className={`w-5 text-right font-semibold ${live ? 'text-live' : ''}`}>{goals}</span>}
      </span>
    )
    return (
      <a key={m.id} href={matchLink(l.id, m.home, m.away)} onClick={() => { scroll = window.scrollY }}
        className="grid grid-cols-[2.7rem_1fr_4.2rem] items-center gap-2 border-b border-line px-4 py-2.5 last:border-0 hover:bg-hover sm:grid-cols-[3.5rem_1fr_5.5rem]">
        <span className={`text-sm ${live ? 'font-semibold text-live' : 'text-muted'}`}>{live ? `${m.minute}'` : done ? 'FT' : off ? 'Off' : clock(m.kickoff)}</span>
        <span className="min-w-0 space-y-1.5">{side(m.home, pick === 'home_win', m.home_goals)}{side(m.away, pick === 'away_win', m.away_goals)}</span>
        <span className="border-l border-line pl-3 text-center leading-snug">
          {p && <><span className="block font-semibold">{p.predicted_score}</span><span className="block text-sm text-muted">{pct(p.outcome[p.pick])}</span></>}
          {saved && <><span className="block font-semibold">{saved.predicted_score}</span><span className={`block text-sm ${saved.result?.correct ? 'text-muted' : 'text-live'}`}>{saved.result ? (saved.result.correct ? 'Right' : 'Wrong') : ''}</span></>}
        </span>
      </a>
    )
  }

  const sections = leagues.map((l) => ({ l, rows: (data[l.id] ?? []).filter((m) => dayKey(m.kickoff) === shown) })).filter((s) => s.rows.length)
  return (
    <>
      <div ref={strip} className="panel relative flex overflow-x-auto border-b border-line [scrollbar-width:none] sm:mb-4 sm:border-0">
        {dates.map((d) => (
          <button key={d} aria-pressed={d === shown} onClick={() => onDate(d)}
            className={`shrink-0 border-b-[3px] px-4 pb-2.5 pt-3 text-sm ${d === shown ? 'border-orange font-semibold' : 'border-transparent text-muted hover:text-ink'}`}>{label(d)}</button>
        ))}
      </div>

      {sections.map(({ l, rows }) => (
        <section key={l.id} className="panel mb-2.5 sm:mb-4">
          <h2 className="flex items-baseline justify-between border-b border-line px-4 py-2.5 text-sm">
            <a href={`#/tables/${l.id}`} className="hover:underline"><b className="font-semibold">{l.name}</b> <span className="text-muted">{l.country}</span></a>
            <span className="w-[4.2rem] text-center text-xs text-muted sm:w-[5.5rem] sm:pl-3">Prediction</span>
          </h2>
          {rows.map((m) => row(l, m))}
        </section>
      ))}
      {!sections.length && <p className="panel p-4 text-muted">{!shown ? 'Loading matches' : error && !every.length ? error : 'No matches on this day.'}</p>}
      <p className="px-4 pt-2 sm:px-0"><a href="#/any" className="underline underline-offset-4">Predict any two teams</a></p>
    </>
  )
}
