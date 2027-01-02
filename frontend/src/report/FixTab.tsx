import { useState, type FormEvent } from 'react'
import { approve } from '../api'
import type { Fix, Report } from '../types'
import LessonText from './LessonText'

const STATE: Record<Fix['state'], string> = {
  proposed: 'Waiting for a teacher',
  edited: 'Edited. Waiting for a teacher',
  approved: 'Approved',
}

/** The message is under the button, so on a small screen it could be out of sight. */
function bringIntoSight(message: HTMLElement | null) {
  message?.scrollIntoView({ block: 'nearest' })
}

export default function FixTab({
  report,
  onChange,
  adminKey,
  onAdminKey,
}: {
  report: Report
  onChange: (report: Report) => void
  /** Kept in memory by the page. It is never saved anywhere. */
  adminKey: string
  onAdminKey: (key: string) => void
}) {
  if (report.fixes.length === 0) return <p className="text-xl">No description has been written for this page yet.</p>
  return (
    <div className="space-y-16">
      {report.fixes.map((fix) => (
        <OneFix key={fix.block_id} fix={fix} report={report} onChange={onChange} adminKey={adminKey} onAdminKey={onAdminKey} />
      ))}
    </div>
  )
}

function OneFix({
  fix,
  report,
  onChange,
  adminKey,
  onAdminKey,
}: {
  fix: Fix
  report: Report
  onChange: (report: Report) => void
  adminKey: string
  onAdminKey: (key: string) => void
}) {
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const figure = report.blocks.find((block) => block.id === fix.block_id)
  const keyId = `key-${fix.block_id}`

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (sending) return
    setSending(true)
    setError('')
    try {
      onChange(await approve(report.id, fix.block_id, adminKey))
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setSending(false)
    }
  }

  return (
    <article>
      {figure && (
        <h2 className="text-2xl leading-snug font-bold">
          <LessonText words={figure.content} lang={report.language} />
        </h2>
      )}
      <p className="mt-6">
        <LessonText words={fix.description} lang={report.language} className="text-[1.75rem] leading-[1.55]" enClassName="mt-3" />
      </p>
      <p className="mt-6">{fix.words} words</p>
      <p role="status" className="display-type mt-6 text-[2.5rem]">
        {STATE[fix.state]}
      </p>
      {fix.state !== 'approved' && (
        <form onSubmit={onSubmit} className="mt-6">
          <label htmlFor={keyId} className="block font-bold">
            Teacher's admin key
          </label>
          <div className="mt-2 flex flex-wrap gap-3">
            <input
              id={keyId}
              type="password"
              autoComplete="off"
              value={adminKey}
              onChange={(event) => onAdminKey(event.target.value)}
              className="w-full max-w-72 border-2 border-ink bg-paper px-4 py-3"
            />
            <button type="submit" aria-disabled={sending} className="bg-ink px-6 py-3 text-xl font-bold text-paper">
              {sending ? 'Approving' : 'Approve'}
            </button>
          </div>
          {error && (
            <p ref={bringIntoSight} role="alert" className="mt-4 border-4 border-ink p-4 font-bold">
              {error}
            </p>
          )}
        </form>
      )}
    </article>
  )
}
