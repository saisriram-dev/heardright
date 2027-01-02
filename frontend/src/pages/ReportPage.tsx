import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getReport } from '../api'
import Heading from '../Heading'
import ReportView from '../report/ReportView'
import type { Report } from '../types'

export default function ReportPage() {
  const { id = '' } = useParams()
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    setReport(null)
    setError('')
    getReport(id).then(
      (loaded) => current && setReport(loaded),
      (problem: Error) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [id, tries])

  if (report) return <ReportView key={report.id} report={report} onChange={setReport} />

  if (error) {
    return (
      <>
        <Heading>This report didn't open</Heading>
        <p role="alert" className="mt-8 text-xl">
          {error}
        </p>
        <button type="button" onClick={() => setTries(tries + 1)} className="mt-8 bg-ink px-6 py-3 text-xl font-bold text-paper">
          Try again
        </button>
      </>
    )
  }

  return (
    <>
      <Heading>Opening the report</Heading>
      <p className="mt-8 text-xl">This usually takes a few seconds.</p>
    </>
  )
}
