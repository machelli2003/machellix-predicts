import { League, Season as SeasonData, TableRow, useApi } from '../api'
import { Shirt, useClubs } from '../clubs'

const chance = (n: number) => (n === 0 ? '' : n < 1 ? '<1%' : n > 99 && n < 100 ? '>99%' : `${Math.round(n)}%`)

/** The stronger the chance, the stronger the shade. */
function Heat({ value, tone }: { value?: number; tone: 'good' | 'bad' }) {
  const colour = tone === 'good' ? '58 124 214' : '244 122 32'
  return (
    <td className="num border-l-2 border-ground px-2 font-semibold" style={value && value >= 1 ? { background: `rgb(${colour} / ${0.08 + (0.42 * value) / 100})` } : undefined}>
      {value === undefined ? '' : chance(value) || <span className="font-normal text-muted">0%</span>}
    </td>
  )
}

export function Season({ league }: { league: League }) {
  const { data: table, error } = useApi<TableRow[]>(`/${league.id}/table`, 600000)
  const { data: sim } = useApi<SeasonData>(`/${league.id}/season`)
  const { club } = useClubs()
  if (error && !table) return <p className="text-accent">{error}</p>
  if (!table) return <p className="text-muted">Loading the table</p>
  const odds = new Map(sim?.teams.map((t) => [t.team, t]))
  const wide = 'num hidden pr-3 sm:table-cell'
  return (
    <section className="mx-auto max-w-3xl">
      <h2 className="text-2xl font-bold">How the {league.name} could finish</h2>
      <p className="mt-1 text-sm text-muted">{sim ? `We played the remaining fixtures 10,000 times, using results up to ${new Date(sim.results_to).toLocaleDateString([], { day: 'numeric', month: 'long' })}. A stronger colour means more likely.` : 'Simulating the rest of the season'}</p>
      <table className="mt-5 w-full text-sm">
        <thead><tr className="border-b-2 border-ink align-bottom">
          <th className="w-7 py-2 text-left">#</th><th className="text-left">Team</th><th className={wide}>Played</th>
          <th className="num pr-3">Pts</th><th className="num hidden pr-3 sm:table-cell">Final pts</th><th className="num px-2">Title</th><th className="num px-2">Top {league.top}</th><th className="num px-2">Down</th>
        </tr></thead>
        <tbody>{table.map((r) => {
          const o = odds.get(r.team), c = club(r.team)
          return (
            <tr key={r.team} className={`border-b ${r.position === league.top || r.position === league.teams - league.releg ? 'border-muted' : 'border-line/60'}`}>
              <td className="py-2.5 text-muted">{r.position}</td>
              <td className="pr-2 font-semibold"><span className="flex items-center gap-2"><Shirt colours={c.colours} />{c.name}</span></td>
              <td className={wide}>{r.played}</td>
              <td className="num pr-3 font-bold">{r.points}</td><td className="num hidden pr-3 sm:table-cell">{o ? Math.round(o.expected_points) : ''}</td>
              <Heat value={o?.title} tone="good" /><Heat value={o?.top} tone="good" /><Heat value={o?.relegation} tone="bad" />
            </tr>
          )
        })}</tbody>
      </table>
      <p className="mt-3 text-sm text-muted">Down means finishing in the bottom {league.releg}.{league.id === 'bundesliga' || league.id === 'ligue1' ? ' The play-off place above it is not counted.' : ''}</p>
    </section>
  )
}
