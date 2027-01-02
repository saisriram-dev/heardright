import type { Report } from '../types'
import Roll from './Roll'
import { colour } from './status'

/** Two slabs that are turned towards each other. roll = false when the visitor has just seen them on the run page. */
export default function Band({ report, roll = true }: { report: Report; roll?: boolean }) {
  return (
    <div className="band" data-still={!roll}>
      <div className="slabs">
        <Slab when="Before the fix" status={report.status_before} score={report.scores.before} roll={roll} className="slab-before" />
        <svg className="slab-arrow" viewBox="0 0 100 80" aria-hidden="true">
          <path d="M4 28h50V6l42 34-42 34V52H4z" fill="currentColor" />
        </svg>
        <Slab when="After the fix" status={report.status_after} score={report.scores.after} roll={roll} className="slab-after" />
      </div>
    </div>
  )
}

function Slab({
  when,
  status,
  score,
  roll,
  className,
}: {
  when: string
  status: Report['status_after']
  score: number | null
  roll: boolean
  className: string
}) {
  const measured = status !== null && score !== null
  return (
    <section className={`slab ${className}`} style={colour(measured ? status : 'unknown')}>
      <div>
        <p className="text-[1.05rem] font-bold">{when}</p>
        <h2 className="display-type">{measured ? (status === 'pass' ? 'Lesson passed' : 'Lesson failed') : 'Not measured yet'}</h2>
      </div>
      {measured && (
        <p className="display-type slab-score">
          <Roll score={score} roll={roll} />
        </p>
      )}
    </section>
  )
}
