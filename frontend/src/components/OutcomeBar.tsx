import { Outcome } from '../api'
import { useClubs } from '../clubs'

export function OutcomeBar({ outcome, home, away, className = '' }: { outcome: Outcome; home: string; away: string; className?: string }) {
  const kit = useClubs().kits(home, away)
  return (
    <div className={`flex overflow-hidden rounded-sm border border-muted/60 ${className}`} aria-hidden="true">
      <div style={{ width: `${outcome.home_win}%`, background: kit.home[0] }} />
      <div className="border-x border-muted/60 bg-line" style={{ width: `${outcome.draw}%` }} />
      <div style={{ width: `${outcome.away_win}%`, background: kit.away[0] }} />
    </div>
  )
}
