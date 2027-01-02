import type { Report } from '../types'

const COLOUR = { fail: 'bg-fail text-paper', pass: 'bg-pass text-paper' }

/** The left half is the arrow: it points into the right half. On a phone it points down. */
export default function Band({ report }: { report: Report }) {
  return (
    <div className="band">
      <div className="band-arrow-edge">
        <Half when="Before the fix" status={report.status_before} score={report.scores.before} className="band-arrow" />
      </div>
      <Half when="After the fix" status={report.status_after} score={report.scores.after} className="band-after" />
    </div>
  )
}

function Half({
  when,
  status,
  score,
  className,
}: {
  when: string
  status: Report['status_after']
  score: number | null
  className: string
}) {
  const measured = status !== null && score !== null
  return (
    <section className={`${className} ${measured ? COLOUR[status] : 'bg-paper text-ink'}`}>
      <p className="text-xl font-bold">{when}</p>
      <div className="mt-4 flex items-center gap-x-[3vw]">
        <h2 className="display-type band-words">
          {measured ? (
            <>
              Lesson <br />
              {status === 'pass' ? 'passed' : 'failed'}
            </>
          ) : (
            'Not measured yet'
          )}
        </h2>
        {measured && (
          <p className="display-type band-score">
            {score}
            <span className="sr-only"> out of 100</span>
          </p>
        )}
      </div>
    </section>
  )
}
