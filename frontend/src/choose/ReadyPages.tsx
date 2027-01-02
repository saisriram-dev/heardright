import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fileUrl, getReport, getReports } from '../api'
import { englishName, titleLang } from '../languages'
import type { ReportListItem } from '../types'

export default function ReadyPages() {
  const [pages, setPages] = useState<ReportListItem[] | null>(null)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)

  useEffect(() => {
    let current = true
    setError('')
    getReports().then(
      (loaded) => current && setPages(loaded),
      (problem: Error) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [tries])

  if (error) {
    return (
      <div className="mt-6">
        <p role="alert" className="text-xl">
          {error}
        </p>
        <button type="button" onClick={() => setTries(tries + 1)} className="mt-6 bg-ink px-6 py-3 text-xl font-bold text-paper">
          Try again
        </button>
      </div>
    )
  }
  if (!pages) return <p className="mt-6 text-xl">Loading the ready pages.</p>
  if (pages.length === 0) return <p className="mt-6 text-xl">No page is ready yet.</p>

  return (
    <>
      <p className="mt-6 text-xl">
        {pages.every((page) => page.is_sample)
          ? 'No real textbook page is ready yet. Until then, open this hand-made sample.'
          : 'Choose a page to open its report.'}
      </p>
      <ul className="mt-6 grid grid-cols-[repeat(auto-fill,minmax(min(100%,17rem),1fr))] gap-8">
        {pages.map((page) => (
          <li key={page.id}>
            <Card page={page} />
          </li>
        ))}
      </ul>
    </>
  )
}

function Card({ page }: { page: ReportListItem }) {
  const [credit, setCredit] = useState('')
  const [broken, setBroken] = useState(false)

  // The list has no credit, so it comes from the full report. Without it the card still works.
  useEffect(() => {
    let current = true
    getReport(page.id).then(
      (report) => current && setCredit(report.source.credit),
      () => {},
    )
    return () => {
      current = false
    }
  }, [page.id])

  return (
    <Link to={`/report/${encodeURIComponent(page.id)}`} className="group block">
      {page.is_sample && <span className="block bg-marigold px-4 py-2 text-xl font-bold">Sample data</span>}
      {broken ? (
        <span className="block border-2 border-ink p-6">The picture of this page didn't load. The report still opens.</span>
      ) : (
        <img
          src={fileUrl(page.page_image_url)}
          alt=""
          className="block w-full border-2 border-ink group-hover:outline-4 group-hover:outline-ink"
          onError={() => setBroken(true)}
        />
      )}
      <span lang={titleLang(page.title, page.language)} className="mt-4 block text-2xl leading-snug font-bold underline underline-offset-4">
        {page.title}
      </span>
      <span className="mt-2 block">
        {englishName(page.language)}, Class {page.class_level}
      </span>
      {credit && <span className="block">Credit: {credit}</span>}
    </Link>
  )
}
