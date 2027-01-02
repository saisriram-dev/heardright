import { Link } from 'react-router-dom'
import { ownName } from '../languages'
import type { Report } from '../types'

export default function LanguageSwitch({ report }: { report: Report }) {
  const others = Object.entries(report.same_page_in).filter(([code]) => code !== report.language)
  if (others.length === 0) return null
  return (
    <nav aria-label="This page in other languages">
      <ul className="flex flex-wrap items-center gap-4">
        <li lang={report.language} aria-current="page" className="pill cursor-default">
          {ownName(report.language)}
        </li>
        {others.map(([code, id]) => (
          <li key={code}>
            <Link to={`/report/${encodeURIComponent(id)}`} lang={code} className="pill">
              {ownName(code)}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}
