import type { Attempt, Question } from '../types'
import LessonText from './LessonText'

/** What the Listener picked. If it did not pick the same thing every time, also how often. */
export default function Votes({ attempt, question, lang }: { attempt: Attempt; question: Question; lang: string }) {
  const votes = new Map<number, number>()
  attempt.choices.forEach((choice) => votes.set(choice, (votes.get(choice) ?? 0) + 1))
  return [...votes].map(([choice, times]) => {
    const option = question.options[choice]
    return (
      <div key={choice} className="mt-2">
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
      </div>
    )
  })
}
