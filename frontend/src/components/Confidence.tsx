export function Confidence({ level }: { level: string }) {
  const n = { Low: 1, Medium: 2, High: 3 }[level] ?? 1
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className="flex items-end gap-0.5" aria-hidden="true">
        {[1, 2, 3].map((i) => <span key={i} className={`w-1.5 rounded-sm ${i <= n ? 'bg-orange' : 'bg-muted/35'}`} style={{ height: 5 + i * 4 }} />)}
      </span>
      {level} confidence
    </span>
  )
}
