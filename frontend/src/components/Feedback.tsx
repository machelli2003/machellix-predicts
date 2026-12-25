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
      <button onClick={open} className="rounded-[3px] px-2 py-2 text-sm text-white/85 hover:text-white">Feedback</button>
      <dialog ref={box} aria-labelledby="feedback-title" className="m-auto w-[min(27rem,calc(100vw-2rem))] rounded-[4px] bg-panel p-5 text-ink backdrop:bg-black/50">
        <h2 id="feedback-title" className="text-lg font-semibold">{state === 'sent' ? 'Feedback sent' : 'Send feedback'}</h2>
        {state === 'sent' ? (
          <>
            <p className="mt-2 text-muted">Thanks. Your message has been saved.</p>
            <button onClick={() => box.current?.close()} className="button mt-5">Close</button>
          </>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-4">
            <label className="block text-sm text-muted">What was confusing, wrong or missing?
              <textarea required minLength={3} maxLength={2000} rows={5} className="field" value={message} onChange={(e) => setMessage(e.target.value)} />
            </label>
            <label className="block text-sm text-muted">Your name (optional)
              <input maxLength={80} autoComplete="name" className="field" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {problem && <p className="text-sm text-live">{problem}</p>}
            <div className="flex items-center gap-2">
              <button disabled={state === 'sending'} className="button">{state === 'sending' ? 'Sending' : 'Send'}</button>
              <button type="button" onClick={() => box.current?.close()} className="px-4 py-3 text-muted hover:text-ink">Cancel</button>
            </div>
          </form>
        )}
      </dialog>
    </>
  )
}
