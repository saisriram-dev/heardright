import type { Attempt, DropReason, Question, Report } from '../types'
import LessonText from './LessonText'
import Mark from './Mark'

// The sentences from contract/API_CONTRACT.md.
const DROPPED: Record<DropReason, string> = {
  guessable: 'Dropped: you can guess it without the lesson',
  unclear: "Dropped: even a sighted reader can't answer it from this page",
  repeat: 'Dropped: another question already asks this',
  drawing: 'Dropped: it asks how a line is drawn, not what it means',
}

export default function ExamTab({
  report,
  selected,
  onShowAll,
}: {
  report: Report
  selected: string | null
  onShowAll: () => void
}) {
  const shown = report.exam.filter((question) => !selected || question.about === selected)
  const kept = shown.filter((question) => question.kept)
  const dropped = shown.filter((question) => !question.kept)

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p role="status" className="font-bold">
          {selected ? 'Only questions about the chosen figure' : 'All questions'}: {kept.length} kept, {dropped.length} dropped
        </p>
        {selected && (
          <button type="button" onClick={onShowAll} className="border-2 border-ink px-4 py-2 font-bold">
            Show all questions
          </button>
        )}
      </div>
      <h2 className="sr-only">Questions in the exam</h2>
      {kept.length === 0 && <p className="mt-6">No questions were kept here.</p>}
      <ol>
        {kept.map((question) => (
          <li key={question.id} className="border-b-2 border-ink py-8">
            <QuestionWords question={question} lang={report.language} />
            <dl className="mt-6 grid gap-6 sm:grid-cols-2">
              <Picked when="before" attempt={question.before} question={question} lang={report.language} />
              <Picked when="after" attempt={question.after} question={question} lang={report.language} />
            </dl>
          </li>
        ))}
      </ol>
      {dropped.length > 0 && (
        <>
          <h2 className="display-type mt-16 text-5xl/[0.85]">Dropped questions</h2>
          <p className="mt-4">These don't count in the score.</p>
          <ol>
            {dropped.map((question) => (
              <li key={question.id} className="border-b-2 border-ink py-8">
                {question.dropped_because && (
                  <p className="mb-4 text-xl font-bold">{DROPPED[question.dropped_because]}</p>
                )}
                <QuestionWords question={question} lang={report.language} />
              </li>
            ))}
          </ol>
        </>
      )}
    </>
  )
}

function QuestionWords({ question, lang }: { question: Question; lang: string }) {
  return (
    <>
      <h3 className="text-[1.625rem] leading-snug font-bold">
        <LessonText words={question.ask} lang={lang} />
      </h3>
      <ul className="mt-5 grid gap-3 sm:grid-cols-2">
        {question.options.map((option, i) => (
          <li key={i} className={`px-4 py-3 ${i === question.answer ? 'border-4 border-ink' : 'border-2 border-ink/40'}`}>
            <LessonText words={option} lang={lang} className="text-xl" enClassName="" />
            {i === question.answer && <span className="mt-2 block font-bold">Right answer</span>}
          </li>
        ))}
      </ul>
    </>
  )
}

function Picked({
  when,
  attempt,
  question,
  lang,
}: {
  when: 'before' | 'after'
  attempt: Attempt | null
  question: Question
  lang: string
}) {
  const votes = new Map<number, number>()
  attempt?.choices.forEach((choice) => votes.set(choice, (votes.get(choice) ?? 0) + 1))
  return (
    <div>
      <dt>Listener's pick {when}</dt>
      {attempt ? (
        <>
          <dd className={`flex items-center gap-2 text-2xl font-bold ${attempt.passed ? 'text-pass' : 'text-fail'}`}>
            <Mark passed={attempt.passed} />
            {attempt.passed ? 'Right' : 'Wrong'}
          </dd>
          {[...votes].map(([choice, times]) => {
            const option = question.options[choice]
            return (
              <dd key={choice} className="mt-2">
                {option ? (
                  <LessonText words={option} lang={lang} className="text-xl" enClassName="" />
                ) : (
                  <span className="block text-xl">The lesson doesn't say</span>
                )}
                {votes.size > 1 && (
                  <span className="block">
                    {times} of {attempt.choices.length} tries
                  </span>
                )}
              </dd>
            )
          })}
        </>
      ) : (
        <dd className="text-xl font-bold">Not measured yet</dd>
      )}
    </div>
  )
}
