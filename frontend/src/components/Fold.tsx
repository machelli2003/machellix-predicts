import { ReactNode } from 'react'

/** A quiet row that opens when tapped. */
export function Fold({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group border-t border-line last:border-b">
      <summary className="flex cursor-pointer list-none items-center justify-between py-3.5 font-semibold [&::-webkit-details-marker]:hidden">
        {title}
        <svg viewBox="0 0 12 12" className="h-3 w-3 text-muted group-open:rotate-180" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="m2 4 4 4 4-4" /></svg>
      </summary>
      <div className="pb-6 pt-1">{children}</div>
    </details>
  )
}
