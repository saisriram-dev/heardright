import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, startRun } from '../api'
import { englishName, LANGUAGES, ownName } from '../languages'
import { isPdf, remember, smallCopy, type MyPage } from '../myPage'

const MOST_MB = 10
const LONGEST_TITLE = 200
const CLASSES = ['8', '9', '10']

interface Values {
  file: File | null
  page: string
  title: string
  language: string
  class_level: string
  allowed: boolean
}
type Field = keyof Values
type Mistakes = Partial<Record<Field, string>>

const ORDER: Field[] = ['file', 'page', 'title', 'language', 'class_level', 'allowed']

function findMistakes(v: Values): Mistakes {
  const found: Mistakes = {}
  if (!v.file) found.file = 'Choose a PDF, PNG or JPG file.'
  else if (!/\.(pdf|png|jpe?g)$/i.test(v.file.name)) found.file = 'This file is not a PDF, PNG or JPG. Choose another one.'
  else if (v.file.size === 0) found.file = 'This file is empty. Choose another one.'
  else if (v.file.size > MOST_MB * 1_000_000)
    found.file = `This file is ${(Math.ceil(v.file.size / 100_000) / 10).toFixed(1)} MB. The limit is ${MOST_MB} MB.`
  if (v.file && isPdf(v.file) && !/^0*[1-9][0-9]{0,5}$/.test(v.page.trim()))
    found.page = 'Type the page number in the PDF, like 12.'
  const letters = [...v.title.trim()].length
  if (letters === 0) found.title = 'Type a title for the lesson.'
  else if (letters > LONGEST_TITLE) found.title = `This title has ${letters} letters. The limit is ${LONGEST_TITLE}.`
  if (!v.language) found.language = 'Choose the language of the page.'
  if (!v.class_level) found.class_level = 'Choose a class.'
  if (!v.allowed) found.allowed = "Tick this box if you're allowed to use the page. Without it we can't take the page."
  return found
}

/** The backend says what is wrong in one sentence, not which field it means. */
function fieldOf({ status, message }: ApiError): Field | null {
  if (status === 413) return 'file'
  if (status === 403) return 'allowed'
  if (status !== 400) return null
  if (/^Page \d|which page/i.test(message)) return 'page'
  if (/title/i.test(message)) return 'title'
  if (/languages/i.test(message)) return 'language'
  if (/class/i.test(message)) return 'class_level'
  if (/file|PDF/i.test(message)) return 'file'
  return null
}

function bringIntoSight(box: HTMLElement | null) {
  box?.scrollIntoView({ block: 'nearest' })
}

const BOX = 'border-2 border-ink bg-paper px-4 py-3'

export default function OwnPageForm({ before }: { before: MyPage | null }) {
  const navigate = useNavigate()
  const form = useRef<HTMLFormElement>(null)
  const [values, setValues] = useState<Values>({
    file: before?.file ?? null,
    page: before?.page?.toString() ?? '',
    title: before?.title ?? '',
    language: before?.language ?? '',
    class_level: before?.class_level.toString() ?? '',
    allowed: false,
  })
  const [mistakes, setMistakes] = useState<Mistakes>({})
  const [refused, setRefused] = useState<{ message: string; paused: boolean } | null>(null)
  const [sending, setSending] = useState(false)
  const [goTo, setGoTo] = useState<Field | null>(null)

  useEffect(() => {
    if (!goTo) return
    form.current?.querySelector<HTMLElement>(`[name="${goTo}"]`)?.focus()
    setGoTo(null)
  }, [goTo])

  function change<F extends Field>(field: F, value: Values[F]) {
    setValues((now) => ({ ...now, [field]: value }))
    setMistakes((now) => ({ ...now, [field]: undefined, ...(field === 'file' && { page: undefined }) }))
  }

  function show(found: Mistakes) {
    setMistakes(found)
    setGoTo(ORDER.find((field) => found[field]) ?? null)
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (sending) return
    setRefused(null)
    const found = findMistakes(values)
    show(found)
    const { file } = values
    if (!file || ORDER.some((field) => found[field])) return

    setSending(true)
    const wanted = {
      page: isPdf(file) ? Number(values.page) : undefined,
      language: values.language,
      class_level: Number(values.class_level),
      title: values.title.trim(),
      i_may_use_this: values.allowed,
    }
    try {
      const run = await startRun({ ...wanted, file })
      remember(run.id, { ...wanted, file, file_name: file.name, picture: await smallCopy(file) })
      navigate(`/run/${encodeURIComponent(run.id)}`)
    } catch (problem) {
      const error = problem instanceof ApiError ? problem : new ApiError('Something went wrong on this page. Please try again.', 0)
      const field = fieldOf(error)
      if (field) show({ [field]: error.message })
      else setRefused({ message: error.message, paused: error.status === 503 })
      setSending(false)
    }
  }

  const about = (field: Field) => ({
    name: field,
    'aria-invalid': mistakes[field] ? true : undefined,
    'aria-describedby': mistakes[field] ? `${field}-mistake` : undefined,
  })

  return (
    <>
      <p className="mt-6 text-xl">Uploads may be paused right now. The ready pages still work.</p>
      <form ref={form} onSubmit={onSubmit} noValidate className="mt-8 max-w-xl space-y-8">
        <div className="relative">
          <p id="file-label" className="font-bold">
            Page file
          </p>
          <p id="file-help">
            PDF, PNG or JPG. {MOST_MB} MB at most.
          </p>
          <input
            id="file"
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            required
            {...about('file')}
            aria-labelledby="file-label file-button file-name"
            aria-describedby={`file-help${mistakes.file ? ' file-mistake' : ''}`}
            onChange={(event) => {
              const file = event.target.files?.[0]
              if (file) change('file', file)
            }}
            className="peer sr-only"
          />
          <div className="mt-2 flex flex-wrap items-center gap-4 peer-focus-visible:outline-3 peer-focus-visible:outline-offset-3 peer-focus-visible:outline-ruled">
            <label id="file-button" htmlFor="file" className="cursor-pointer border-2 border-ink px-6 py-3 font-bold hover:underline">
              {values.file ? 'Choose another file' : 'Choose a file'}
            </label>
            <span id="file-name" className="min-w-0 break-all">
              {values.file?.name ?? 'No file chosen'}
            </span>
          </div>
          <Mistake field="file" mistakes={mistakes} />
        </div>

        {values.file && isPdf(values.file) && (
          <div>
            <label htmlFor="page" className="block font-bold">
              Page number in the PDF
            </label>
            <input
              id="page"
              inputMode="numeric"
              autoComplete="off"
              required
              {...about('page')}
              value={values.page}
              onChange={(event) => change('page', event.target.value)}
              className={`${BOX} mt-2 w-32`}
            />
            <Mistake field="page" mistakes={mistakes} />
          </div>
        )}

        <div>
          <label htmlFor="title" className="block font-bold">
            Lesson title
          </label>
          <input
            id="title"
            autoComplete="off"
            required
            {...about('title')}
            value={values.title}
            onChange={(event) => change('title', event.target.value)}
            className={`${BOX} mt-2 w-full`}
          />
          <Mistake field="title" mistakes={mistakes} />
        </div>

        <Choices legend="Language of the page" field="language" mistakes={mistakes}>
          {LANGUAGES.map(({ code, note }) => (
            <Choice key={code} about={about('language')} checked={values.language === code} onChoose={() => change('language', code)}>
              <span lang={code}>{ownName(code)}</span> {englishName(code)}
              {note && ` (${note})`}
            </Choice>
          ))}
        </Choices>

        <Choices legend="Class" field="class_level" mistakes={mistakes}>
          {CLASSES.map((level) => (
            <Choice key={level} about={about('class_level')} checked={values.class_level === level} onChoose={() => change('class_level', level)}>
              {level}
            </Choice>
          ))}
        </Choices>

        <div>
          <label className="flex w-fit cursor-pointer items-center gap-3 py-2 font-bold">
            <input
              type="checkbox"
              required
              {...about('allowed')}
              checked={values.allowed}
              onChange={(event) => change('allowed', event.target.checked)}
              className="size-6 shrink-0 accent-ink"
            />
            I'm allowed to use this page
          </label>
          <Mistake field="allowed" mistakes={mistakes} />
        </div>

        <div>
          <button type="submit" aria-disabled={sending} className="bg-ink px-8 py-4 text-2xl font-bold text-paper">
            {sending ? 'Sending the page' : 'Test this page'}
          </button>
          {refused && (
            <div ref={bringIntoSight} role="alert" className="mt-6 border-4 border-ink p-6">
              <p className="text-xl font-bold">{refused.message}</p>
              {refused.paused && (
                <a href="#ready" className="mt-4 inline-block text-xl underline underline-offset-4">
                  Open a ready page
                </a>
              )}
            </div>
          )}
        </div>
      </form>
    </>
  )
}

function Mistake({ field, mistakes }: { field: Field; mistakes: Mistakes }) {
  if (!mistakes[field]) return null
  return (
    <p id={`${field}-mistake`} className="mt-3 border-l-8 border-ink bg-marigold px-4 py-2 font-bold">
      {mistakes[field]}
    </p>
  )
}

function Choices({ legend, field, mistakes, children }: { legend: string; field: Field; mistakes: Mistakes; children: ReactNode }) {
  return (
    <fieldset>
      <legend className="font-bold">{legend}</legend>
      <div className="mt-2 flex flex-wrap gap-3">{children}</div>
      <Mistake field={field} mistakes={mistakes} />
    </fieldset>
  )
}

function Choice({
  about,
  checked,
  onChoose,
  children,
}: {
  about: { name: string }
  checked: boolean
  onChoose: () => void
  children: ReactNode
}) {
  return (
    <label className={`flex cursor-pointer items-center gap-3 border-2 border-ink px-4 py-3 ${checked ? 'bg-ink text-paper' : ''}`}>
      <input type="radio" required {...about} checked={checked} onChange={onChoose} className="size-5 shrink-0 accent-marigold" />
      <span>{children}</span>
    </label>
  )
}
