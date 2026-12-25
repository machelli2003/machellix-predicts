import { useEffect, useMemo, useState } from 'react'
import { CalendarDays, CheckCheck, ListOrdered, Moon, Sun, Ticket } from 'lucide-react'
import { League, useApi } from './api'
import { Clubs } from './clubs'
import { AnyMatch } from './components/AnyMatch'
import { Feedback } from './components/Feedback'
import { MatchDetail } from './components/MatchDetail'
import { Matches } from './components/Matches'
import { Record } from './components/Record'
import { Season } from './components/Season'
import { Slips } from './components/Slips'

const TABS = [['', 'Matches', CalendarDays], ['slips', '5 odds', Ticket], ['tables', 'Tables', ListOrdered], ['results', 'Our results', CheckCheck]] as const

/** A stray % in a typed or cut-off link must not break the page. */
const decode = (s: string) => { try { return decodeURIComponent(s) } catch { return s } }

/** The address holds the page, so matches can be shared and the back button works. */
function useRoute() {
  const read = () => location.hash.replace(/^#\/?/, '').split('/').map(decode)
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const change = () => setRoute(read())
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  return route
}

/** Says nothing for the first two seconds, so a quick load doesn't flicker. */
function Starting({ error }: { error: string }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [])
  if (seconds < 2) return null
  return <p role="status" className="panel p-4">{seconds > 150 && error ? error : 'Starting the server. The first visit can take about a minute, then the matches will show here.'}</p>
}

export default function App() {
  const [page = '', a = '', b = '', c = ''] = useRoute()
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const [date, setDate] = useState('')
  const { data: leagues, error } = useApi<League[]>('/leagues')
  const clubs = useMemo(() => Object.assign({}, ...(leagues ?? []).map((l) => l.clubs)), [leagues])
  const league = leagues?.find((l) => l.id === a) ?? leagues?.[0]
  const tab = TABS.some(([p]) => p === page) ? page : ''
  const flip = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private window: lasts until reload */ }
    setTheme(next)
  }
  const Icon = theme === 'dark' ? Sun : Moon

  return (
    <Clubs.Provider value={clubs}>
      <header className="bg-navy text-white">
        <div className="mx-auto flex h-14 max-w-[760px] items-center gap-1 px-4 sm:px-0">
          <a href="#/" className="mr-auto text-[17px] font-bold">Machellix Predict</a>
          <nav className="mr-3 hidden h-full sm:flex">
            {TABS.map(([p, label]) => <a key={p} href={`#/${p}`} aria-current={tab === p ? 'page' : undefined} className={`flex items-center border-b-[3px] px-3 pt-[3px] ${tab === p ? 'border-orange' : 'border-transparent text-white/75 hover:text-white'}`}>{label}</a>)}
          </nav>
          <Feedback page={location.hash || 'Matches'} />
          <button onClick={flip} aria-label={theme === 'dark' ? 'Switch to light' : 'Switch to dark'} className="-mr-2 sm:mr-0 rounded-[3px] p-2 text-white/85 hover:text-white"><Icon size={19} /></button>
        </div>
      </header>

      <main className="mx-auto max-w-[760px] pb-24 sm:pb-10 sm:pt-4">
        {!leagues || !league ? <Starting error={error} />
          : page === 'match' && b && c ? <MatchDetail key={`${a}${b}${c}`} league={league} home={b} away={c} />
            : page === 'tables' ? <Season leagues={leagues} league={league} />
              : page === 'slips' ? <Slips />
              : page === 'results' ? <Record leagues={leagues} />
                : page === 'any' ? <AnyMatch leagues={leagues} />
                  : <Matches leagues={leagues} date={date} onDate={setDate} />}
        <p className="px-4 pt-6 text-xs text-muted sm:px-0">18+. These are estimates and they are often wrong. Don't bet money you can't lose.</p>
      </main>

      <nav className="fixed inset-x-0 bottom-0 grid grid-cols-4 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] sm:hidden">
        {TABS.map(([p, label, TabIcon]) => (
          <a key={p} href={`#/${p}`} aria-current={tab === p ? 'page' : undefined} className={`flex flex-col items-center gap-0.5 py-2 text-xs ${tab === p ? 'font-semibold' : 'text-muted'}`}><TabIcon size={20} strokeWidth={tab === p ? 2.3 : 1.7} />{label}</a>
        ))}
      </nav>
    </Clubs.Provider>
  )
}
