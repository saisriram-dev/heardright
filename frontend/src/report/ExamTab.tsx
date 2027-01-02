import { useState, type CSSProperties } from 'react'
import type { Attempt, DropReason, Question, Report } from '../types'
import type { View } from './heardParts'
import LessonText from './LessonText'
import Mark from './Mark'
import { colour, statusOf } from './status'
import Votes from './Votes'

// The sentences from contract/API_CONTRACT.md.
const DROPPED: Record<DropReason, string> = {
  guessable: 'Dropped: you can guess it without the lesson',
  unclear: "Dropped: even a sighted reader can't answer it from this page",
  repeat: 'Dropped: another question already asks this',
  drawing: 'Dropped: it asks how a line is drawn, not what it means',
}

const changed = ({ before, after }: Question) => before !== null && after !== null && before.passed !== after.passed

export default function ExamTab({
  report,
  view,
  selected,
  onShowAll,
}: {
  report: Report
  view: View
  selected: string | null
  onShowAll: () => void
}) {
  const [open, setOpen] = useState<string[]>([])
  // Rows turn over when somebody switches, not when this tab opens.
  const [seen, setSeen] = useState({ view, switched: false })
  if (seen.view !== view) setSeen({ view, switched: true })

  const numbers = new Map(report.exam.filter((question) => question.kept).map(({ id }, i) => [id, i + 1]))
  const shown = report.exam.filter((question) => !selected || question.about === selected)
  const kept = shown.filter((question) => question.kept)
  const dropped = shown.filter((question) => !question.kept)
  const turning = kept.filter(changed)

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p role="status" className="plate py-1.5 font-bold">
          {selected ? 'Only questions about the chosen figure' : 'All questions'}: {kept.length} kept, {dropped.length} dropped
        </p>
        {selected && (
          <button type="button" onClick={onShowAll} className="pill">
            Show all questions
          </button>
        )}
      </div>
      <h2 className="sr-only">Questions in the exam</h2>
      {kept.length === 0 && <p className="plate w-fit">No questions were kept here.</p>}
      <ol>
        {kept.map((question) => (
          <Row
            key={question.id}
            question={question}
            number={numbers.get(question.id)!}
            view={view}
            lang={report.language}
            open={open.includes(question.id)}
            onToggle={() => setOpen((now) => (now.includes(question.id) ? now.filter((id) => id !== question.id) : [...now, question.id]))}
            turn={seen.switched && changed(question) ? turning.indexOf(question) : null}
          />
        ))}
      </ol>
      {dropped.length > 0 && (
        <details className="dropped">
          <summary>
            <h2>Dropped questions: {dropped.length}</h2>
          </summary>
          <p className="mt-3">These don't count in the score.</p>
          <ol className="mt-4 space-y-4">
            {dropped.map((question) => (
              <li key={question.id} className="paper">
                {question.dropped_because && <p className="mb-3 font-bold">{DROPPED[question.dropped_because]}</p>}
                <h3 className="mb-4 text-xl leading-snug font-bold">
                  <LessonText words={question.ask} lang={report.language} />
                </h3>
                <Options question={question} lang={report.language} />
              </li>
            ))}
          </ol>
        </details>
      )}
    </>
  )
}

function Row({
  question,
  number,
  view,
  lang,
  open,
  onToggle,
  turn,
}: {
  question: Question
  number: number
  view: View
  lang: string
  open: boolean
  onToggle: () => void
  /** Its place among the rows that turn over. null = it stays still. */
  turn: number | null
}) {
  const more = `more-${question.id}`
  return (
    <li
      className={`row ${turn === null ? '' : `flip-${view}`}`}
      data-row={question.id}
      style={{ ...colour(statusOf(question[view]?.passed)), '--i': turn ?? 0 } as CSSProperties}
    >
      <h3>
        <button type="button" aria-expanded={open} aria-controls={open ? more : undefined} onClick={onToggle}>
          <span className="row-number">{number}</span>
          <span className="row-question">
            <LessonText words={question.ask} lang={lang} enClassName="mt-0.5" />
          </span>
          <Chip when="Before" attempt={question.before} now={view === 'before'} />
          {view === 'after' ? (
            <Chip when="After" attempt={question.after} now />
          ) : (
            <span className="chip" data-now="false" style={colour('unknown')}>
              After: ?
            </span>
          )}
        </button>
      </h3>
      {open && (
        <div id={more} className="more">
          <Options question={question} lang={lang} />
          <dl className="mt-5 grid gap-5 sm:grid-cols-2">
            <Picked when="before" attempt={question.before} question={question} lang={lang} />
            <Picked when="after" attempt={question.after} question={question} lang={lang} />
          </dl>
        </div>
      )}
    </li>
  )
}

function Chip({ when, attempt, now }: { when: string; attempt: Attempt | null; now: boolean }) {
  return (
    <span className="chip" data-now={now} style={colour(statusOf(attempt?.passed))}>
      <span className="sr-only">{when}: </span>
      {attempt ? (
        <>
          <Mark passed={attempt.passed} />
          {attempt.passed ? 'Right' : 'Wrong'}
        </>
      ) : (
        'Not measured yet'
      )}
    </span>
  )
}

function Options({ question, lang }: { question: Question; lang: string }) {
  return (
    <ul className="options">
      {question.options.map((option, i) => (
        <li key={i} className="option" data-right={i === question.answer}>
          <LessonText words={option} lang={lang} className="text-lg" enClassName="" />
          {i === question.answer && <span className="block font-bold">Right answer</span>}
        </li>
      ))}
    </ul>
  )
}

function Picked({
  when,
  attempt,
  question,
  lang,
}: {
  when: View
  attempt: Attempt | null
  question: Question
  lang: string
}) {
  return (
    <div>
      <dt>Listener's pick {when}</dt>
      {attempt ? (
        <>
          <dd className={`flex items-center gap-2 text-xl font-bold ${attempt.passed ? 'text-pass' : 'text-fail'}`}>
            <Mark passed={attempt.passed} />
            {attempt.passed ? 'Right' : 'Wrong'}
          </dd>
          <dd>
            <Votes attempt={attempt} question={question} lang={lang} />
          </dd>
        </>
      ) : (
        <dd className="text-xl font-bold">Not measured yet</dd>
      )}
    </div>
  )
}
