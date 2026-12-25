import { FormEvent, useState } from 'react'
import { League, TableRow, matchLink, useApi } from '../api'
import { useClubs } from '../clubs'

export function AnyMatch({ leagues }: { leagues: League[] }) {
  const [league, setLeague] = useState(leagues[0].id)
  const [home, setHome] = useState('')
  const [away, setAway] = useState('')
  const { data: table } = useApi<TableRow[]>(`/${league}/table`)
  const { name } = useClubs()
  const teams = table?.map((r) => r.team).sort((a, b) => name(a).localeCompare(name(b))) ?? []
  const submit = (e: FormEvent) => { e.preventDefault(); location.hash = matchLink(league, home, away) }
  return (
    <form onSubmit={submit} className="panel">
      <h1 className="panel-title">Predict any two teams</h1>
      <div className="space-y-4 p-4">
        <label className="block text-sm text-muted">League
          <select className="field" value={league} onChange={(e) => { setLeague(e.target.value); setHome(''); setAway('') }}>{leagues.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select>
        </label>
        {([['Home', home, setHome, away], ['Away', away, setAway, home]] as const).map(([label, value, set, other]) => (
          <label key={label} className="block text-sm text-muted">{label}
            <select required className="field" value={value} onChange={(e) => set(e.target.value)}>
              <option value="">Choose a team</option>
              {teams.filter((t) => t !== other).map((t) => <option key={t} value={t}>{name(t)}</option>)}
            </select>
          </label>
        ))}
        <button className="button">Show prediction</button>
      </div>
    </form>
  )
}
