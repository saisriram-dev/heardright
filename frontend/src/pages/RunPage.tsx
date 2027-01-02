import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, getReport, getReports, getRun } from '../api'
import Heading from '../Heading'
import { recall } from '../myPage'
import Band from '../report/Band'
import OwnPicture from '../run/OwnPicture'
import StepList from '../run/StepList'
import type { Report, Run } from '../types'
import { useWorld } from '../world'

const ASK_EVERY_MS = 1500
const RESULT_MS = 1200 // about a second, after the band's arrow has started to move

export default function RunPage() {
  const { id = '' } = useParams()
  return <OneRun key={id} id={id} />
}

function OneRun({ id }: { id: string }) {
  const navigate = useNavigate()
  const [page] = useState(() => recall(id))
  const [run, setRun] = useState<Run | null>(null)
  const [trouble, setTrouble] = useState('') // we could not ask, but the run may well be going on
  const [lost, setLost] = useState('') // the server does not know this run
  const [report, setReport] = useState<Report | null>(null)
  useWorld(report ? 'dark' : null)

  // The button that was pressed is gone, so the keyboard starts at the top of this page.
  useEffect(() => {
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [])

  // Start at the top, and show the result at the top too, however far down the steps somebody was.
  // The curly brackets matter: new browsers give back a promise here, and React must not get it.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [report])

  useEffect(() => {
    let current = true
    let timer: ReturnType<typeof setTimeout> | undefined

    async function ask() {
      let over = false
      try {
        const now = await getRun(id)
        if (!current) return
        setRun(now)
        setTrouble('')
        over = now.state === 'done' || now.state === 'failed'
      } catch (problem) {
        if (!current) return
        const { status, message } = problem as ApiError
        over = status === 404
        if (over) setLost(message)
        else setTrouble(message)
      }
      if (!over) timer = setTimeout(ask, ASK_EVERY_MS)
    }

    ask()
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [id])

  const reportId = run?.state === 'done' ? run.report_id : null

  useEffect(() => {
    if (!reportId) return
    let current = true
    getReport(reportId).then(
      (loaded) => current && setReport(loaded),
      // The report page shows what went wrong and has its own "Try again".
      () => current && navigate(`/report/${encodeURIComponent(reportId)}`, { replace: true }),
    )
    return () => {
      current = false
    }
  }, [reportId, navigate])

  useEffect(() => {
    if (!report) return
    const timer = setTimeout(
      () => navigate(`/report/${encodeURIComponent(report.id)}`, { replace: true, state: { report } }),
      RESULT_MS,
    )
    return () => clearTimeout(timer)
  }, [report, navigate])

  if (report) {
    return (
      <div className="-mx-6" role="status">
        <title>The result | HeardRight</title>
        <h1 className="sr-only">The result</h1>
        <Band report={report} />
      </div>
    )
  }

  const problem = lost || (run?.state === 'failed' ? (run.error ?? 'The run stopped, and the server did not say why.') : '')
  const listening = run?.state === 'running' && run.steps.some(
    (step) => step.state === 'running' && (step.name === 'listen_before' || step.name === 'listen_after'),
  )

  return (
    <>
      <Heading>{problem ? 'This run stopped' : 'Testing your page'}</Heading>
      {page && <p className="mt-6 text-2xl font-bold break-words">{page.title}</p>}

      <div role="status">
        {!problem && trouble && <p className="mt-6 border-4 border-ink p-4 text-xl font-bold">{trouble} We keep asking.</p>}
        {!trouble && run?.state === 'queued' && <p className="mt-6 text-xl">Your page is waiting for its turn.</p>}
      </div>
      {problem && <Stopped id={id} problem={problem} />}

      <div className="mt-10 grid gap-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="self-start lg:sticky lg:top-6">
          <OwnPicture page={page} dark={listening} />
        </div>
        {run ? <StepList steps={run.steps} stopped={run.state === 'failed'} /> : !lost && <p className="text-xl">Asking the server how far it is.</p>}
      </div>
    </>
  )
}

function Stopped({ id, problem }: { id: string; problem: string }) {
  const [example, setExample] = useState('/app#ready')

  useEffect(() => {
    let current = true
    getReports().then(
      (ready) => {
        const best = ready.find((report) => !report.is_sample) ?? ready[0]
        if (current && best) setExample(`/report/${encodeURIComponent(best.id)}`)
      },
      () => {}, // the link then goes to the list of ready pages
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <div className="mt-8 max-w-4xl border-4 border-ink p-6">
      <p role="alert" className="text-xl font-bold">
        {problem}
      </p>
      <div className="mt-6 flex flex-wrap items-center gap-x-8 gap-y-4 text-xl">
        <Link to="/app#own" state={{ again: id }} className="bg-ink px-6 py-3 font-bold text-paper">
          Try again
        </Link>
        <Link to={example} className="underline underline-offset-4">
          Open a ready example
        </Link>
      </div>
    </div>
  )
}
