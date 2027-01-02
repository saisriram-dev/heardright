import { useEffect, useState } from 'react'
import { useLocation, useParams } from 'react-router-dom'
import { getReport } from '../api'
import Heading from '../Heading'
import ReportView from '../report/ReportView'
import type { Report } from '../types'
import { useWorld } from '../world'

export default function ReportPage() {
  const { id = '' } = useParams()
  // A run that just finished hands its report over, so the screen does not go empty. It is still loaded fresh below.
  const handed: Report | undefined = useLocation().state?.report
  const ready = handed?.id === id ? handed : null
  const [report, setReport] = useState<Report | null>(ready)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)
  useWorld(report ? null : 'dark') // an open report chooses its own

  useEffect(() => {
    let current = true
    setReport(ready)
    setError('')
    getReport(id).then(
      (loaded) => current && setReport(loaded),
      (problem: Error) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [id, tries])

  // A slow answer can come back after the visitor opened another report. Then it must not replace that one.
  const change = (changed: Report) => setReport((now) => (now?.id === changed.id ? changed : now))

  if (report) return <ReportView key={report.id} report={report} onChange={change} seenBefore={ready !== null} />

  if (error) {
    return (
      <div className="plate w-fit max-w-full p-8">
        <Heading>This report didn't open</Heading>
        <p role="alert" className="mt-8 text-xl">
          {error}
        </p>
        <button type="button" onClick={() => setTries(tries + 1)} className="button-gold mt-8">
          Try again
        </button>
      </div>
    )
  }

  return (
    <div className="plate w-fit max-w-full p-8">
      <Heading>Opening the report</Heading>
      <p className="mt-8 text-xl">This usually takes a few seconds.</p>
    </div>
  )
}
