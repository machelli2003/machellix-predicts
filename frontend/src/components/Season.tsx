import { useEffect, useRef } from 'react'
import { League, Season as SeasonData, TableRow, useApi } from '../api'
import { Disc, useClubs } from '../clubs'

const chance = (n?: number) => (n === undefined || n === 0 ? '' : n < 1 ? '<1%' : n > 99 && n < 100 ? '>99%' : `${Math.round(n)}%`)

export function Season({ leagues, league }: { leagues: League[]; league: League }) {
  const { data: table, error } = useApi<TableRow[]>(`/${league.id}/table`, 600000)
  const { data: sim } = useApi<SeasonData>(`/${league.id}/season`)
  const { name } = useClubs()
  const strip = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const on = strip.current?.querySelector<HTMLElement>('[aria-current]')
    if (strip.current && on) strip.current.scrollLeft = on.offsetLeft - 16
  }, [league.id])
  const odds = new Map(sim?.teams.map((t) => [t.team, t]))
  return (
    <>
      <div ref={strip} className="panel relative flex overflow-x-auto border-b border-line [scrollbar-width:none] sm:mb-4 sm:border-0">
        {leagues.map((l) => <a key={l.id} href={`#/tables/${l.id}`} aria-current={l.id === league.id ? 'page' : undefined} className={`shrink-0 border-b-[3px] px-4 pb-2.5 pt-3 text-sm ${l.id === league.id ? 'border-orange font-semibold' : 'border-transparent text-muted hover:text-ink'}`}>{l.name}</a>)}
      </div>
      <div className="panel">
        {!table ? <p className="p-4 text-muted">{error || 'Loading the table'}</p> : (
          <table className="w-full">
            <thead><tr className="border-b border-line text-xs text-muted [&>th]:py-2.5 [&>th]:font-normal">
              <th className="w-10 pl-4 text-left">#</th><th className="text-left">Team</th><th className="w-8 text-right sm:w-12">P</th><th className="hidden w-12 text-right sm:table-cell">GD</th><th className="w-9 text-right sm:w-12">Pts</th><th className="w-14 text-right sm:w-20">Title</th><th className="w-[4.4rem] pr-4 text-right sm:w-24">Down</th>
            </tr></thead>
            <tbody>{table.map((r) => {
              const o = odds.get(r.team), top = r.position <= league.top, down = r.position > league.teams - league.releg
              return (
                <tr key={r.team} className="border-b border-line last:border-0">
                  <td className={`border-l-[3px] py-2.5 pl-[13px] text-sm text-muted ${top ? 'border-l-navy' : down ? 'border-l-orange' : 'border-l-transparent'}`} style={top ? { borderLeftColor: '#4a78c4' } : undefined}>{r.position}</td>
                  <td className="py-2.5"><span className="flex items-center gap-2.5"><Disc id={r.team} /><span className="leading-tight">{name(r.team)}</span></span></td>
                  <td className="text-right text-muted">{r.played}</td><td className="hidden text-right text-muted sm:table-cell">{r.goal_difference > 0 ? '+' : ''}{r.goal_difference}</td><td className="text-right font-semibold">{r.points}</td>
                  <td className="text-right text-sm text-muted">{chance(o?.title)}</td><td className="pr-4 text-right text-sm text-muted">{chance(o?.relegation)}</td>
                </tr>
              )
            })}</tbody>
          </table>
        )}
      </div>
      <p className="px-4 pt-3 text-sm text-muted sm:px-0">Title and Down are our estimates of winning the league and finishing in the bottom {league.releg}, from playing out the season 10,000 times.</p>
    </>
  )
}
