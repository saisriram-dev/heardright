import { useRef, useState, type FormEvent } from 'react'
import { approve, getReport, retest } from '../api'
import type { Fix, Report, RetestResult } from '../types'
import LessonText from './LessonText'
import { plant, type Planted } from './plant'
import { retestWords } from './retestWords'
import TurnCards from './TurnCards'
import WordsBox from './WordsBox'

const STATE: Record<Fix['state'], string> = {
  proposed: 'Waiting for a teacher',
  edited: 'Edited. Waiting for a teacher',
  approved: 'Approved',
}

const SECOND_BUTTON = 'border-2 border-ink px-6 py-3 text-xl font-bold aria-disabled:opacity-60'

interface Tested {
  result: RetestResult
  /** The words in the box when this was tested */
  words: string
  /** true = these words had a planted mistake */
  planted: boolean
}

/** The message is under the button, so on a small screen it could be out of sight. */
function bringIntoSight(message: HTMLElement | null) {
  message?.scrollIntoView({ block: 'nearest' })
}

export default function OneFix({
  fix,
  report,
  onChange,
  adminKey,
  onAdminKey,
}: {
  fix: Fix
  report: Report
  onChange: (report: Report) => void
  adminKey: string
  onAdminKey: (key: string) => void
}) {
  const saved = fix.description.text
  const [text, setText] = useState(saved)
  // The last planted mistake, and the words it was planted in. It stays when somebody types on, for the warning below.
  const [mistake, setMistake] = useState<(Planted & { before: string }) | null>(null)
  const [presses, setPresses] = useState(0)
  const [nothingToChange, setNothingToChange] = useState(false)
  const [busy, setBusy] = useState<'test' | 'plant' | 'save' | null>(null)
  const working = useRef(false) // at once, so that a fast second press is stopped too
  const [tested, setTested] = useState<Tested | null>(null)
  const [turned, setTurned] = useState(false)
  const [back, setBack] = useState(false)
  const [error, setError] = useState<{ at: 'test' | 'save'; words: string } | null>(null)
  const stateLine = useRef<HTMLParagraphElement>(null)

  const figure = report.blocks.find((block) => block.id === fix.block_id)
  const questions = report.exam.filter((question) => question.kept && question.about === fix.block_id)
  const changed = text.trim() !== saved.trim()
  const planted = mistake !== null && mistake.text === text
  const shown = turned && tested ? { ...tested, ...retestWords(tested.result, tested.planted) } : null
  const id = (name: string) => `${name}-${fix.block_id}`

  function start(what: 'test' | 'plant' | 'save') {
    working.current = true
    setBusy(what)
    setTurned(false)
    setBack(false)
    setError(null)
  }
  function stop() {
    working.current = false
    setBusy(null)
  }

  function type(words: string) {
    setText(words)
    setBack(false)
    setNothingToChange(false)
    if (words === saved || words === mistake?.before) setMistake(null)
  }

  async function test(words: string, isPlanted: boolean) {
    start(isPlanted ? 'plant' : 'test')
    try {
      const result = await retest(report.id, { block_id: fix.block_id, description: words, keep: false })
      setTested({ result, words, planted: isPlanted })
      setTurned(true)
    } catch (problem) {
      setError({ at: 'test', words: (problem as Error).message })
    } finally {
      stop()
    }
  }

  function onPlant() {
    if (working.current) return
    // A second press plants another mistake in the same words. It never piles one mistake on another.
    const before = planted ? mistake.before : text
    const next = plant(before, presses)
    setNothingToChange(!next)
    if (!next) return
    setPresses(presses + 1)
    setMistake({ ...next, before })
    setText(next.text)
    void test(next.text, true)
  }

  function onPutBack() {
    if (working.current) return
    setText(saved)
    setMistake(null)
    setNothingToChange(false)
    setTurned(false)
    setError(null)
    setBack(true)
    // Once the cards have turned back, their coloured sides go, so they don't keep the cards tall.
    setTimeout(() => setTested((now) => (now === tested ? null : now)), 1000)
  }

  async function onSave(event: FormEvent) {
    event.preventDefault()
    if (working.current) return
    start('save')
    let kept = false
    try {
      if (changed) {
        await retest(report.id, { block_id: fix.block_id, description: text, keep: true }, adminKey)
        kept = true
      }
      const approved = await approve(report.id, fix.block_id, adminKey)
      const fresh = await getReport(report.id).catch(() => approved)
      setText(text.trim())
      setMistake(null)
      onChange(fresh)
      requestAnimationFrame(() => stateLine.current?.focus()) // the form is gone now
    } catch (problem) {
      const words = (problem as Error).message
      if (kept) await getReport(report.id).then(onChange, () => {})
      setError({ at: 'save', words: kept ? `Your words are saved, but not approved yet. ${words}` : words })
    } finally {
      stop()
    }
  }

  return (
    <article data-fix={fix.block_id}>
      {figure && (
        <h2 className="text-2xl leading-snug font-bold">
          <LessonText words={figure.content} lang={report.language} />
        </h2>
      )}
      <p ref={stateLine} tabIndex={-1} role="status" className="display-type mt-6 w-fit text-[2.5rem]">
        {STATE[fix.state]}
      </p>

      <label htmlFor={id('words')} className="mt-6 block font-bold">
        What she hears for this figure. Change it and test it.
      </label>
      <div className="mt-2">
        <WordsBox
          id={id('words')}
          describedBy={id('change')}
          lang={report.language}
          text={text}
          parts={planted ? mistake.parts : null}
          readOnly={busy !== null}
          onText={type}
        />
      </div>
      <div id={id('change')} role="status" className="text-xl font-bold">
        {planted && <p className="mt-3">{mistake.says}</p>}
        {nothingToChange && (
          <p className="mt-3">We can't plant a mistake here. These words have no number and no two point letters to change.</p>
        )}
        {back && <p className="mt-3">The saved words are back.</p>}
      </div>

      <div className="mt-6 flex flex-wrap gap-3">
        <button
          type="button"
          aria-disabled={busy !== null}
          onClick={() => !working.current && void test(text, planted)}
          className="bg-ink px-6 py-3 text-xl font-bold text-paper aria-disabled:opacity-60"
        >
          {busy === 'test' ? 'Listening...' : 'Test my version'}
        </button>
        <button type="button" aria-disabled={busy !== null} onClick={onPlant} className={`bg-marigold ${SECOND_BUTTON}`}>
          {busy === 'plant' ? 'Listening...' : 'Plant a mistake'}
        </button>
        <button type="button" aria-disabled={busy !== null} onClick={onPutBack} className={SECOND_BUTTON}>
          Put it back
        </button>
      </div>
      {error?.at === 'test' && <Problem words={error.words} />}

      <div role="status" data-result>
        {(busy === 'test' || busy === 'plant') && <p className="sr-only">Listening</p>}
        {shown && (
          <div ref={bringIntoSight} className="pt-8">
            <p className="display-type text-5xl/[0.95]">{shown.headline}</p>
            {shown.more.map((line) => (
              <p key={line} className="mt-3 text-xl">
                {line}
              </p>
            ))}
            <p className="mt-3 text-xl">
              Lesson score with these words: <strong>{shown.result.score}</strong>
              {report.scores.after !== null && (
                <>
                  . With the saved words: <strong>{report.scores.after}</strong>
                </>
              )}
              .
            </p>
            {shown.planted && mistake && mistake.text === shown.words && mistake.before.trim() !== saved.trim() && (
              <p className="mt-3">Your own changes were in these words too, not only the planted mistake.</p>
            )}
            {shown.words !== text && <p className="mt-3 font-bold">You changed the words after this test. Test again to see what they do.</p>}
          </div>
        )}
      </div>

      <h3 className="mt-8 text-xl font-bold">
        {questions.length === 0 ? 'The exam has no question about this figure.' : 'The questions about this figure'}
      </h3>
      {questions.length > 0 && (
        <TurnCards questions={questions} result={tested?.result ?? null} turned={turned} lang={report.language} />
      )}

      {fix.description.en.trim() && (
        <>
          <h3 className="mt-8 font-bold">The saved words in English</h3>
          <p lang="en" className="mt-1 whitespace-pre-line">
            {fix.description.en}
          </p>
        </>
      )}
      <p className="mt-4">Saved version: {fix.words} words</p>

      {planted ? (
        <p className="mt-8 text-xl font-bold">There is a planted mistake in the box, so it can't be saved. Put it back first.</p>
      ) : (
        (changed || fix.state !== 'approved') && (
          <form onSubmit={onSave} className="mt-8">
            {mistake && (
              <p className="mb-4 text-xl font-bold">You planted a mistake in these words. {mistake.says} Check that it is gone before you save.</p>
            )}
            <label htmlFor={id('key')} className="block font-bold">
              Teacher's admin key
            </label>
            <div className="mt-2 flex flex-wrap gap-3">
              <input
                id={id('key')}
                type="password"
                autoComplete="off"
                value={adminKey}
                onChange={(event) => onAdminKey(event.target.value)}
                className="w-full max-w-72 border-2 border-ink bg-paper px-4 py-3"
              />
              <button type="submit" aria-disabled={busy !== null} className="bg-ink px-6 py-3 text-xl font-bold text-paper aria-disabled:opacity-60">
                {busy === 'save' ? (changed ? 'Saving' : 'Approving') : changed ? 'Save and approve' : 'Approve'}
              </button>
            </div>
            {error?.at === 'save' && <Problem words={error.words} />}
          </form>
        )
      )}
    </article>
  )
}

function Problem({ words }: { words: string }) {
  return (
    <p ref={bringIntoSight} role="alert" className="mt-4 border-4 border-ink p-4 font-bold">
      {words}
    </p>
  )
}
