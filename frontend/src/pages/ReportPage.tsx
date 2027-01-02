import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { getReport } from '../api'
import Heading from '../Heading'
import type { Report } from '../types'

export default function ReportPage() {
  const { id = '' } = useParams()
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState('')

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
  }, [id])

  return (
    <>
      {report?.is_sample && <p className="mb-8 bg-marigold px-4 py-3 font-bold">Sample data</p>}
      <Heading>Report</Heading>
      {error && (
        <p role="alert" className="mt-6">
          {error}
        </p>
      )}
    </>
  )
}
