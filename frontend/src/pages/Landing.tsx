import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useCalmChosen, useStill } from '../calm'
import CalmButton from '../CalmButton'
import '../landing.css'
import Captions, { followSound } from '../landing/Captions'
import { openLikeACircle } from '../landing/circle'
import Results from '../landing/Results'
import { useLessonSound, type Lesson } from '../landing/useLessonSound'
import { AllWords, ChangingWord } from '../PictureWord'
import { can3d } from '../three/can3d'
import { FILES, open3d, type Opened } from '../three/open'
import type { Theme } from '../three/world'

/** at = where the chapter link goes. from, to = when its words are on screen. All are 0 to 1 of the scroll. */
const CHAPTERS = [
  { id: 'book', name: 'Book', at: 0, from: -1, to: 0.115 },
  { id: 'page', name: 'Page', at: 0.25, from: 0.2, to: 0.325 },
  { id: 'silence', name: 'Silence', at: 0.47, from: 0.425, to: 0.52 },
  { id: 'exam', name: 'Exam', at: 0.635, from: 0.6, to: 0.675 },
  { id: 'race', name: 'Race', at: 0.82, from: 0.755, to: 0.88 },
  { id: 'night', name: 'Night', at: 1, from: 0.95, to: 2 },
]
const LAST = CHAPTERS.length - 1
/** Everything the visitor can be at: the six worlds, then the results under them. */
const PLACES = [...CHAPTERS.map(({ id }) => id), 'results']
const RESULTS = PLACES.length - 1
/** The two worlds with sound */
const LESSONS: Record<string, Lesson> = { silence: 'before', race: 'after' }

// The worlds belong to the track, not to the whole page: the results come after it.
const room = () => (document.querySelector<HTMLElement>('.landing-track')?.offsetHeight ?? 0) - window.innerHeight
const progress = () => Math.min(1, Math.max(0, window.scrollY / (room() || 1)))

/** The words come up one by one. A screen reader gets the sentence once, as a whole. */
function Rise({ children }: { children: string }) {
  return (
    <>
      <span className="sr-only">{children}</span>
      <span aria-hidden="true">
        {children.split(' ').map((word, i) => (
          <span key={i}>
            {i > 0 && ' '}
            <span className="w">
              <i style={{ '--i': i } as CSSProperties}>{word}</i>
            </span>
          </span>
        ))}
      </span>
    </>
  )
}

export default function Landing() {
  const chosen = useCalmChosen()
  const still = useStill()
  const [able] = useState(can3d)
  const [failed, setFailed] = useState(false)
  const calm = still || !able || failed
  const [ready, setReady] = useState(false)
  const [files, setFiles] = useState(0)
  const [theme, setTheme] = useState<Theme>('sea')
  const [shown, setShown] = useState(0) // -1 = between two chapters
  const [current, setCurrent] = useState(0) // -1 = in the results
  const [over, setOver] = useState<'none' | 'part' | 'all'>('none') // how much of the screen the results cover
  const host = useRef<HTMLDivElement>(null)
  const bar = useRef<HTMLSpanElement>(null)
  const opened = useRef<Opened>(null)
  const last = useRef(0)
  const navigate = useNavigate()
  const gone = useRef<() => void>(null)
  const open = calm || ready
  const sound = useLessonSound((open && LESSONS[CHAPTERS[shown]?.id]) || null, (loudness, part) => {
    opened.current?.speak(loudness)
    if (!calm) followSound(part)
  })

  // Pressing the button on and off again gives the 3D a second try.
  useEffect(() => {
    if (chosen) setFailed(false)
  }, [chosen])

  useLayoutEffect(() => {
    const linked = PLACES.findIndex((id) => `#${id}` === window.location.hash)
    const toTop = () => {
      window.scrollTo({ top: 0, behavior: 'instant' })
      gone.current?.()
    }
    const showPlace = (at: number) => document.getElementById(PLACES[at])?.scrollIntoView({ behavior: 'instant' })
    if (calm) {
      // Stay at the chapter the visitor was reading.
      const at = last.current || linked
      if (at > 0) showPlace(at)
      last.current = 0
      setOver('none')
      // The visitor is in the world that lies on the middle of the screen.
      const look = () => {
        const middle = window.innerHeight / 2
        setShown(CHAPTERS.findIndex(({ id }) => {
          const box = document.getElementById(id)!.getBoundingClientRect()
          return box.top <= middle && box.bottom > middle
        }))
      }
      look()
      window.addEventListener('scroll', look, { passive: true })
      window.addEventListener('resize', look)
      return () => {
        window.removeEventListener('scroll', look)
        window.removeEventListener('resize', look)
        toTop()
      }
    }

    function follow() {
      const p = progress()
      opened.current?.setProgress(p)
      if (bar.current) bar.current.style.transform = `scaleX(${p})`
      const now = CHAPTERS.findIndex(({ from, to }) => p >= from && p <= to)
      setShown(now)
      const top = document.getElementById('results')!.getBoundingClientRect().top
      setOver(top >= window.innerHeight ? 'none' : top > 80 ? 'part' : 'all')
      if (top <= 80) {
        last.current = RESULTS
        return setCurrent(-1)
      }
      if (now < 0) return
      last.current = now
      setCurrent(now)
    }
    if (linked === RESULTS) showPlace(linked)
    else if (linked > 0) window.scrollTo({ top: CHAPTERS[linked].at * room(), behavior: 'instant' })
    follow()
    window.addEventListener('scroll', follow, { passive: true })
    window.addEventListener('resize', follow)
    opened.current = open3d({
      host: host.current!,
      progress,
      onTheme: setTheme,
      onFile: () => setFiles((count) => count + 1),
      onReady: () => setReady(true),
      onFail: () => setFailed(true),
    })
    return () => {
      window.removeEventListener('scroll', follow)
      window.removeEventListener('resize', follow)
      opened.current?.close()
      opened.current = null
      setReady(false)
      setFiles(0)
      toTop()
    }
  }, [calm])

  /** The words of every chapter lie on the same place, so a link has to move the scroll itself. The focus goes along. */
  function goTo(i: number, smooth: boolean) {
    const section = document.getElementById(CHAPTERS[i].id)
    if (calm) section?.scrollIntoView({ behavior: 'instant' })
    else opened.current?.scrollTo(CHAPTERS[i].at * room(), smooth)
    section?.focus({ preventScroll: true })
  }
  function onChapter(event: MouseEvent, i: number) {
    if (calm || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return // a normal link
    event.preventDefault()
    goTo(i, true)
  }
  /** Tab can reach the last button from everywhere. Then its chapter has to be on screen. */
  function showButton() {
    if (!calm && (progress() < CHAPTERS[LAST].from || over !== 'none')) opened.current?.scrollTo(room(), false)
  }

  function onLastButton(event: MouseEvent<HTMLAnchorElement>) {
    if (calm || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return // a normal link
    event.preventDefault()
    openLikeACircle(event.currentTarget, () => new Promise((done) => {
      gone.current = done
      navigate('/app')
    }))
  }

  const captions = (i: number) => {
    const lesson = LESSONS[CHAPTERS[i].id]
    // In 3D they are drawn before their world comes, but nobody can see or reach them yet. The first drawing is slow.
    return sound.on && open && (
      <Captions lesson={lesson} waiting={!calm && shown !== i} report={sound.report} failed={sound.failed === 'both' || sound.failed === lesson} />
    )
  }

  const waiting = files < FILES ? `Opening the book: ${files} of ${FILES} files are in.` : `All ${FILES} files are in. Building the six worlds…`

  const chapter = (i: number, place: string, words: ReactNode) => (
    <section id={CHAPTERS[i].id} tabIndex={-1} className={`${place} ${calm || shown === i ? 'on' : ''}`}>
      {words}
    </section>
  )

  return (
    <div className={`landing ${calm ? 'landing-calm' : ''}`} data-theme={ready ? theme : 'sea'} data-over={over}>
      <title>{open && shown === 2 ? 'Image.' : 'HeardRight'}</title>
      {!calm && (
        <>
          <div ref={host} className="landing-canvas" />
          <p className="landing-cover" data-open={ready} aria-hidden="true">
            {/* In the first chapter the same words are under the headline. */}
            {shown !== 0 && <span>{waiting}</span>}
          </p>
        </>
      )}
      <header>
        <b className="brand">HeardRight</b>
        <button type="button" className="pill" aria-pressed={sound.on} onClick={sound.toggle}>
          Sound on
        </button>
        <CalmButton />
        <button type="button" className="pill" onClick={() => goTo(LAST, false)}>
          Skip<span className="sr-only"> to the end</span>
        </button>
      </header>
      <main>
        {chapter(0, '', <>
          <h1><Rise>Who tests the lesson?</Rise></h1>
          <p>We test students all the time. HeardRight tests the page first.</p>
          {!calm && (
            <div className="landing-progress" data-open={ready}>
              <label htmlFor="files">{waiting}</label>
              <progress id="files" max={FILES} value={files} />
            </div>
          )}
        </>)}
        {chapter(1, 'end', <>
          <h2><Rise>One real page.</Rise></h2>
          <p>Words, and one graph. Almost the whole lesson is in the graph.</p>
        </>)}
        {chapter(2, 'mid', <>
          {calm ? <AllWords /> : <ChangingWord playing={ready && shown === 2} />}
          <p>Image. In every language, one word is all she hears.</p>
          <p className="tested">Tested in Telugu and Hindi so far.</p>
          {captions(2)}
        </>)}
        {chapter(3, 'mid top', <>
          <h2><Rise>What distance does point B show on the graph?</Rise></h2>
          <p>A real question from the exam. Without the graph, nobody can know.</p>
        </>)}
        {chapter(4, 'top', <>
          <h2><Rise>Now she hears the race.</Rise></h2>
          <p>The hare rests at 60 metres for 7 minutes. The tortoise never stops.</p>
          {captions(4)}
        </>)}
        {chapter(5, 'mid end', <>
          <h2><Rise>Test the lesson, not the student.</Rise></h2>
          <Link to="/app" className="cta" onFocus={showButton} onClick={onLastButton}>Test a page</Link>
        </>)}
        {!calm && <div className="landing-track" />}
        <Results />
      </main>
      <footer>
        {!calm && <span ref={bar} className="landing-bar" />}
        <nav aria-label="Chapters">
          {CHAPTERS.map(({ id, name }, i) => (
            <a key={id} href={`#${id}`} aria-current={!calm && current === i ? 'step' : undefined} onClick={(event) => onChapter(event, i)}>
              {name}
            </a>
          ))}
        </nav>
        <small>Book pages: CLIx, © TISS, CC BY 4.0. Skies: Poly Haven, CC0.</small>
      </footer>
    </div>
  )
}
