import { FormEvent, useRef, useState } from 'react'
import { sendFeedback } from '../api'

export function Feedback({ page }: { page: string }) {
  const box = useRef<HTMLDialogElement>(null)
  const [message, setMessage] = useState('')
  const [name, setName] = useState('')
  const [state, setState] = useState<'write' | 'sending' | 'sent'>('write')
  const [problem, setProblem] = useState('')

  const open = () => { setState('write'); setProblem(''); box.current?.showModal() }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setState('sending')
    try {
      await sendFeedback(message.trim(), name.trim(), page)
      setMessage('')
      setState('sent')
    } catch (err) {
      setProblem((err as Error).message)
      setState('write')
    }
  }

  return (
    <>
      <button onClick={open} className="rounded-md px-2 py-2 text-sm text-cream/80 hover:text-cream">Feedback</button>
      <dialog ref={box} aria-labelledby="feedback-title" className="w-[min(28rem,calc(100vw-2rem))] rounded-lg bg-ground p-5 text-ink backdrop:bg-navy/70">
        <h2 id="feedback-title" className="text-xl font-bold">{state === 'sent' ? 'Feedback sent' : 'Send feedback'}</h2>
        {state === 'sent' ? (
          <>
            <p className="mt-2 text-muted">Thank you. It helps decide what gets fixed next.</p>
            <button onClick={() => box.current?.close()} className="mt-5 w-full rounded-md bg-orange py-3 font-bold text-navy">Close</button>
          </>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-3">
            <label className="block text-sm text-muted">What was confusing, wrong or missing?
              <textarea required minLength={3} maxLength={2000} rows={5} className="field mt-1" value={message} onChange={(e) => setMessage(e.target.value)} />
            </label>
            <label className="block text-sm text-muted">Your name (optional)
              <input maxLength={80} autoComplete="name" className="field mt-1" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {problem && <p className="text-sm text-accent">{problem}</p>}
            <div className="flex gap-3">
              <button type="button" onClick={() => box.current?.close()} className="flex-1 rounded-md border border-line py-3 font-semibold">Cancel</button>
              <button disabled={state === 'sending'} className="flex-1 rounded-md bg-orange py-3 font-bold text-navy disabled:opacity-60">{state === 'sending' ? 'Sending' : 'Send feedback'}</button>
            </div>
          </form>
        )}
      </dialog>
    </>
  )
}
