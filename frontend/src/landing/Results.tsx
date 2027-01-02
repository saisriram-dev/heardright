import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { fileUrl, getReports, getStats } from '../api'
import { englishName } from '../languages'
import Roll from '../report/Roll'
import { colour, type Status } from '../report/status'
import type { ReportListItem, Stats } from '../types'
import WakingNotice from '../WakingNotice'
import { PULLS } from './github'

function useLoaded<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [tries, setTries] = useState(0)
  useEffect(() => {
    let current = true
    setError('')
    load().then(
      (loaded) => current && setData(loaded),
      (problem: Error) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [load, tries])
  return { data, error, again: () => setTries(tries + 1) }
}

function Problem({ error, again }: { error: string; again: () => void }) {
  return (
    <div role="alert">
      <p>{error}</p>
      <button type="button" className="button-dark" onClick={again}>Try again</button>
    </div>
  )
}

/** The real pages, the measured numbers, the GitHub check and the credits. Normal page sections, nothing tied to the scroll. */
export default function Results() {
  const reports = useLoaded(getReports)
  const stats = useLoaded(getStats)
  const real = reports.data?.filter((page) => !page.is_sample)

  return (
    <div id="results" tabIndex={-1} className="results">
      <WakingNotice />
      <section aria-labelledby="real-pages">
        <h2 id="real-pages">Real pages, real scores</h2>
        {stats.data && <p>{stats.data.pages_tested} Telugu {stats.data.pages_tested === 1 ? 'page' : 'pages'} tested so far. Open a report to see every question.</p>}
        {reports.error ? <Problem {...reports} /> : !real ? <p>Loading the reports.</p> : real.length === 0 ? <p>No page is ready yet.</p> : (
          <ul role="list" className="results-pages">
            {real.map((page) => <li key={page.id}><Card page={page} /></li>)}
          </ul>
        )}
      </section>

      <section aria-labelledby="measured">
        <h2 id="measured">What we measured</h2>
        {stats.error ? <Problem {...stats} /> : !stats.data ? <p>Loading the numbers.</p> : <Numbers stats={stats.data} />}
        <p className="results-plain">An AI plays the listener, and a teacher must approve every description.</p>
      </section>

      <section aria-labelledby="github">
        <h2 id="github">It also checks on GitHub</h2>
        <p>Two real pull requests from our own project. The first has no descriptions. The second has them.</p>
        <ul role="list" className="results-pulls">
          {PULLS.map((pull) => (
            <li key={pull.number} style={colour(pull.passed ? 'pass' : 'fail')}>
              <b className="results-check"><span aria-hidden="true">{pull.passed ? '✓' : '✕'}</span> {pull.passed ? 'Passed' : 'Failed'}</b>
              <div>
                <a href={pull.url}>{pull.title} #{pull.number}</a>
                <p><b>{pull.check}</b></p>
                {pull.lines.map((line) => <p key={line}>{line}</p>)}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="credits" className="results-credits">
        <h2 id="credits">Credits</h2>
        <ul role="list">
          <li>Textbook pages: CLIx, © TISS, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></li>
          <li>Skies from <a href="https://polyhaven.com">Poly Haven</a>, CC0</li>
          <li>Fonts: Anek and Atkinson Hyperlegible Next, <a href="https://openfontlicense.org">SIL Open Font License 1.1</a></li>
        </ul>
      </section>
    </div>
  )
}

function Card({ page }: { page: ReportListItem }) {
  const [broken, setBroken] = useState(false)
  return (
    <Link to={`/report/${encodeURIComponent(page.id)}`}>
      {broken ? <span className="results-broken">The picture of this page didn't load. The report still opens.</span>
        : <img src={fileUrl(page.page_image_url)} alt="" onError={() => setBroken(true)} />}
      <b>{englishName(page.language)}, Class {page.class_level}</b>
      <span className="results-scores">
        <Score name="Before" score={page.before} status={page.status_before} />{' '}
        <Score name="After" score={page.after} status={page.status_after ?? 'unknown'} />
      </span>
    </Link>
  )
}

function Score({ name, score, status }: { name: string; score: number | null; status: Status }) {
  return <span style={colour(status)}>{name} {score === null ? 'Not measured yet' : <b>{score}</b>}</span>
}

function Numbers({ stats }: { stats: Stats }) {
  const box = useRef<HTMLUListElement>(null)
  const [seen, setSeen] = useState(false)
  // The digits roll once, when they come on the screen. Until then the real numbers are already there.
  useEffect(() => {
    const watch = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      setSeen(true)
      watch.disconnect()
    })
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])
  const digits = (score: number, spoken: string) => <Roll key={`${spoken} ${seen}`} score={score} roll={seen} spoken={spoken} />
  const { avg_before, avg_after, planted_mistakes: planted, planted_caught: caught, human } = stats

  return (
    <ul role="list" ref={box} className="results-numbers">
      <Number name="Average score of the Telugu pages, before and after" note="Out of 100.">
        {avg_before !== null && avg_after !== null && (
          <>{digits(avg_before, `${avg_before} before, `)}<span aria-hidden="true"> → </span>{digits(avg_after, `${avg_after} after`)}</>
        )}
      </Number>
      <Number name="Planted mistakes" note="It misses some. That is why a teacher approves every description.">
        {planted !== null && caught !== null && (
          <><small>caught</small> {digits(caught, String(caught))} <small>of</small> {digits(planted, String(planted))}</>
        )}
      </Number>
      <Number name="Real listeners, before and after" note={human && `${human.before.people} people heard the page before the fix, ${human.after.people} after it.`}>
        {human && (
          <>{digits(human.before.score, `${human.before.score} before, `)}<span aria-hidden="true"> → </span>{digits(human.after.score, `${human.after.score} after`)}</>
        )}
      </Number>
    </ul>
  )
}

function Number({ name, note, children }: { name: string; note: string | null; children: ReactNode }) {
  return (
    <li>
      <h3>{name}</h3>
      {children ? <p className="results-big">{children}</p> : <p className="results-none">Not measured yet</p>}
      {children && note && <p>{note}</p>}
    </li>
  )
}
