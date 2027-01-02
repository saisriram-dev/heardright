import type { Question, RetestResult } from '../types'
import LessonText from './LessonText'
import Mark from './Mark'
import { cardWords } from './retestWords'
import Votes from './Votes'

/** One card for each question. It turns over when the Listener has answered again. */
export default function TurnCards({
  questions,
  result,
  turned,
  lang,
}: {
  questions: Question[]
  /** Stays for a moment after turned is false again, so the card is not empty while it turns back. */
  result: RetestResult | null
  turned: boolean
  lang: string
}) {
  return (
    <ul className="mt-4 grid gap-4 sm:grid-cols-2">
      {questions.map((question, i) => {
        const now = result?.attempts[question.id]
        const over = turned && now !== undefined
        return (
          <li key={question.id} className="turn-card" data-question={question.id} data-turned={over}>
            <div style={{ transitionDelay: `${i * 70}ms` }}>
              <div inert={over} className="border-2 border-[#8a7a5c] bg-[#fffdf8]">
                <Ask question={question} lang={lang} />
                <p className="mt-4">With the saved words:</p>
                {question.after ? (
                  <p className={`flex items-center gap-2 text-2xl font-bold ${question.after.passed ? 'text-pass' : 'text-fail'}`}>
                    <Mark passed={question.after.passed} />
                    {question.after.passed ? 'Right' : 'Wrong'}
                  </p>
                ) : (
                  <p className="text-xl font-bold">Not measured yet</p>
                )}
              </div>
              {result && now && (
                <div inert={!over} className={`turn-card-back text-paper ${now.passed ? 'bg-pass' : 'bg-fail'}`}>
                  <p className="display-type mb-4 flex items-center gap-3 pt-2 text-[2.25rem]">
                    <Mark passed={now.passed} />
                    {cardWords(question.id, result)}
                  </p>
                  <Ask question={question} lang={lang} />
                  <p className="mt-4">Listener's pick now:</p>
                  <Votes attempt={now} question={question} lang={lang} />
                  {!now.passed && (
                    <>
                      <p className="mt-4">Right answer:</p>
                      <LessonText words={question.options[question.answer]} lang={lang} className="text-xl" enClassName="" />
                    </>
                  )}
                </div>
              )}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function Ask({ question, lang }: { question: Question; lang: string }) {
  return (
    <h4 className="text-xl leading-snug font-bold">
      <LessonText words={question.ask} lang={lang} />
    </h4>
  )
}
