import { useEffect, useState } from 'react'
import { getListening } from '../api'
import type { HumanArm, HumanResult } from '../types'

/** People who listened to this lesson. undefined = still loading, null = not measured yet. */
export default function RealListeners({ reportId }: { reportId: string }) {
  const [result, setResult] = useState<HumanResult | null | undefined>(undefined)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    getListening(reportId).then(
      (loaded) => current && setResult(loaded),
      (problem: Error) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [reportId])

  return (
    <section aria-labelledby="listeners-title" data-listeners className="border-t-4 border-ink pt-8">
      <h2 id="listeners-title" className="display-type text-[2.5rem]">
        Real listeners
      </h2>
      <div role="status" className="mt-4">
        {error ? (
          <p className="text-xl">{error}</p>
        ) : result === undefined ? (
          <p className="text-xl">Loading</p>
        ) : result === null ? (
          <p className="text-2xl font-bold">Not measured yet</p>
        ) : (
          <>
            <dl className="grid gap-6 sm:grid-cols-2">
              <Arm when="Before the fix" arm={result.before} />
              <Arm when="After the fix" arm={result.after} />
            </dl>
            <p className="mt-6">{result.note}</p>
          </>
        )}
      </div>
    </section>
  )
}

function Arm({ when, arm }: { when: string; arm: HumanArm }) {
  return (
    <div>
      <dt className="text-xl font-bold">{when}</dt>
      <dd className="display-type mt-3 text-7xl/[0.85]">
        {arm.score}
        <span className="sr-only"> out of 100</span>
      </dd>
      <dd>
        {arm.people} {arm.people === 1 ? 'person' : 'people'}. {arm.correct} of {arm.total} answers right.
      </dd>
    </div>
  )
}
