import { Link } from 'react-router-dom'
import type { Report } from '../types'

/** The language's name in its own words, straight from the browser. */
function ownName(code: string): string {
  try {
    return new Intl.DisplayNames([code], { type: 'language' }).of(code) ?? code
  } catch {
    return code
  }
}

export default function LanguageSwitch({ report }: { report: Report }) {
  const others = Object.entries(report.same_page_in).filter(([code]) => code !== report.language)
  if (others.length === 0) return null
  return (
    <nav aria-label="This page in other languages">
      <ul className="flex flex-wrap items-center text-2xl font-bold">
        <li lang={report.language} aria-current="page" className="border-4 border-ink bg-ink px-4 py-1 text-paper">
          {ownName(report.language)}
        </li>
        {others.map(([code, id]) => (
          <li key={code}>
            <Link to={`/report/${encodeURIComponent(id)}`} lang={code} className="block border-4 border-ink px-4 py-1 underline underline-offset-4">
              {ownName(code)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
