import { useEffect, useState } from 'react'
import { getLessonSize, lessonHtmlUrl } from '../api'
import type { Report } from '../types'

/** Under 1 MB in KB. Counted like the upload limit: 1 MB = 1,000,000 bytes. */
const inWords = (bytes: number) => (bytes < 999_500 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`)

export default function FixedLesson({ report }: { report: Report }) {
  const [size, setSize] = useState<number | null>(null)

  // A saved description also changes the lesson, so a fresh report is measured again.
  useEffect(() => {
    let current = true
    setSize(null)
    getLessonSize(report.id).then(
      (bytes) => current && setSize(bytes),
      () => {}, // no size is shown then
    )
    return () => {
      current = false
    }
  }, [report])

  return (
    <p className="flex flex-wrap items-center gap-x-6 gap-y-3 border-t-4 border-ink pt-8 text-xl">
      <a href={lessonHtmlUrl(report.id)} target="_blank" rel="noreferrer" className="bg-ink px-6 py-3 font-bold text-paper">
        Download the fixed lesson<span className="sr-only"> (opens in a new tab)</span>
      </a>
      {size !== null && <span data-size>{inWords(size)}</span>}
    </p>
  )
}
