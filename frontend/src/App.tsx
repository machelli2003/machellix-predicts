import { useEffect, useState } from 'react'
import { League, useApi } from './api'
import { Clubs } from './clubs'
import { Feedback } from './components/Feedback'
import { Matches } from './components/Matches'
import { Season } from './components/Season'
import { Record } from './components/Record'

const TABS = ['Matches', 'Season', 'Track record'] as const

function Logo() {
  return (
    <div className="flex items-center gap-2 sm:gap-2.5">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill="#FDF7EC" />
        <path d="M6 23V11l7 8 7-9v13" fill="none" stroke="#14284B" strokeWidth="3.2" strokeLinejoin="round" strokeLinecap="round" />
        <circle cx="26" cy="8" r="3" fill="#F47A20" />
      </svg>
      <h1 className="wide whitespace-nowrap text-[15px] sm:text-xl">Machellix Predict</h1>
    </div>
  )
}

/** Shown until the server answers. Says nothing for the first two seconds, so a quick load doesn't flicker. */
function Waking({ error }: { error: string }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [])
  if (seconds < 2) return null
  if (seconds > 150 && error) return <p className="py-10 text-center text-accent">{error}</p>
  return (
    <div role="status" className="py-16 text-center">
      <p className="text-xl font-bold">Waking up the server</p>
      <p className="mt-2 text-muted">The first visit can take about a minute. This page will load by itself.</p>
    </div>
  )
}

export default function App() {
  const [league, setLeague] = useState('epl')
  const [tab, setTab] = useState<(typeof TABS)[number]>('Matches')
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const { data: leagues, error } = useApi<League[]>('/leagues', 60000)
  const current = leagues?.find((l) => l.id === league)
  const flip = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private window: the choice lasts until reload */ }
    setTheme(next)
  }

  return (
    <Clubs.Provider value={current?.clubs ?? {}}>
      <header className="bg-navy text-cream">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-2 px-4 pt-4">
          <Logo />
          <div className="-mr-2 flex">
            <Feedback page={`${tab}, ${current?.name ?? league}`} />
            <button onClick={flip} className="rounded-md px-2 py-2 text-sm text-cream/80 hover:text-cream" aria-label="Switch between light and dark">{theme === 'dark' ? 'Light' : 'Dark'}</button>
          </div>
          <div className="flex w-full flex-wrap items-end justify-between gap-x-6">
            <nav className="-ml-3 flex">
              {TABS.map((t) => (
                <button key={t} onClick={() => setTab(t)} aria-current={tab === t ? 'page' : undefined}
                  className={`border-b-4 px-3 pb-2.5 pt-3 text-sm font-semibold ${tab === t ? 'border-orange' : 'border-transparent text-cream/75 hover:text-cream'}`}>{t}</button>
              ))}
            </nav>
            <select aria-label="League" value={league} onChange={(e) => setLeague(e.target.value)}
              className="mb-2.5 w-full rounded-md border border-cream/40 bg-navy px-3 py-2 text-base sm:w-auto sm:text-sm">
              {(leagues ?? [{ id: 'epl', name: 'Premier League' }]).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        {!leagues && <Waking error={error} />}
        {current && tab === 'Matches' && <Matches key={league} league={current} />}
        {current && tab === 'Season' && <Season league={current} />}
        {current && tab === 'Track record' && <Record league={current} />}
        <p className="mt-12 border-t border-line pt-4 text-xs text-muted">Predictions are probabilities, not guarantees. If you bet, only stake what you can afford to lose. 18+.</p>
      </main>
    </Clubs.Provider>
  )
}
