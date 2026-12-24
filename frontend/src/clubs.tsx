import { createContext, useContext } from 'react'
import { Club, Side } from './api'

export const Clubs = createContext<Record<string, Club>>({})

/** Look up a team's display name and colours. */
export function useClubs() {
  const clubs = useContext(Clubs)
  const club = (id: string): Club => clubs[id] ?? { name: id, colours: ['#8A93A5', '#FFFFFF'] }
  return {
    club,
    name: (id: string) => club(id).name,
    pick: (p: Side, home: string, away: string) => (p === 'draw' ? 'Draw' : `${club(p === 'home_win' ? home : away).name} win`),
    /** Match colours. When the shirts clash, the away side wears its second colour, as in a real match. */
    kits: (home: string, away: string) => {
      const h = club(home).colours, a = club(away).colours
      if (far(h[0], a[0])) return { home: h, away: a }
      if (far(h[0], a[1])) return { home: h, away: [a[1], a[0]] as [string, string] }
      return { home: h, away: ['#5B6780', '#FFFFFF'] as [string, string] }
    },
  }
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
const far = (a: string, b: string) => Math.hypot(...rgb(a).map((x, i) => x - rgb(b)[i])) > 120

export function Shirt({ colours, className = 'h-5 w-5' }: { colours: [string, string]; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`shrink-0 ${className}`} aria-hidden="true" stroke="rgb(var(--muted))" strokeWidth="0.9" strokeLinejoin="round">
      <path d="M8 3 2 6.5 4.4 11.5 7 10.3V21h10V10.300l2.600 1.200L22 6.500 16 3c-.8 1.600-2.200 2.400-4 2.400S8.800 4.600 8 3Z" fill={colours[0]} />
      <path d="M8 3 2 6.500 4.400 11.500 7 10.300Z M16 3l6 3.500-2.400 5L17 10.300Z" fill={colours[1]} />
    </svg>
  )
}
