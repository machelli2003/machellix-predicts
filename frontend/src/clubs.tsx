import { createContext, useContext } from 'react'
import { Club, Side } from './api'

export const Clubs = createContext<Record<string, Club>>({})

export function useClubs() {
  const clubs = useContext(Clubs)
  const name = (id: string) => clubs[id]?.name ?? id
  return { clubs, name, pick: (p: Side, home: string, away: string) => (p === 'draw' ? 'Draw' : `${name(p === 'home_win' ? home : away)} to win`) }
}

/** A plain two-colour disc in the team's colours. */
export function Disc({ id, size = 16 }: { id: string; size?: number }) {
  const [a, b] = useClubs().clubs[id]?.colours ?? ['#8a93a5', '#c3c8d2']
  return <span aria-hidden="true" className="shrink-0 rounded-full border border-muted/50" style={{ width: size, height: size, background: `linear-gradient(90deg, ${a} 50%, ${b} 50%)` }} />
}
