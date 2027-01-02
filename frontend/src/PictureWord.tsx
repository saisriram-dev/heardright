// The word a screen reader says for a picture, in nine languages. Only for the Silence world on the landing page.
// These are NOT the languages HeardRight works in. Those are in languages.ts.
// A new word also needs its own small font file: see landing.css.
import { useLayoutEffect, useState, type CSSProperties } from 'react'

const WORDS = [
  { lang: 'te', word: 'చిత్రం' },
  { lang: 'hi', word: 'चित्र' },
  { lang: 'ta', word: 'படம்' },
  { lang: 'kn', word: 'ಚಿತ್ರ' },
  { lang: 'ml', word: 'ചിത്രം' },
  { lang: 'bn', word: 'ছবি' },
  { lang: 'gu', word: 'ચિત્ર' },
  { lang: 'pa', word: 'ਤਸਵੀਰ' },
  { lang: 'or', word: 'ଚିତ୍ର' },
]
const FIRST = 2000 // Telugu, in milliseconds
const OTHERS = 600

/** Telugu, then the others once, then Telugu stays. It starts again each time "playing" becomes true. */
export function ChangingWord({ playing }: { playing: boolean }) {
  const [now, setNow] = useState(0)
  useLayoutEffect(() => {
    if (!playing) return
    let timer = 0
    function show(turn: number) {
      setNow(turn % WORDS.length)
      if (turn < WORDS.length) timer = window.setTimeout(() => show(turn + 1), turn === 0 ? FIRST : OTHERS)
    }
    show(0)
    return () => clearTimeout(timer)
  }, [playing])

  return (
    <h2 lang={WORDS[0].lang}>
      <span className="sr-only">{WORDS[0].word}</span>
      <span aria-hidden="true" className="w">
        <i style={{ '--i': 0 } as CSSProperties}>
          {/* All nine always lie on the same place, so the widest one sets the size and nothing moves. */}
          <span className="picture-word">
            {WORDS.map(({ lang, word }, i) => (
              <span key={lang} lang={lang} data-on={i === now}>{word}</span>
            ))}
          </span>
        </i>
      </span>
    </h2>
  )
}

/** The calm version: all nine, and nothing changes. The Telugu word is still the heading. */
export function AllWords() {
  return (
    <ul role="list" className="picture-words">
      {WORDS.map(({ lang, word }, i) => (
        <li key={lang} lang={lang}>{i === 0 ? <h2>{word}</h2> : word}</li>
      ))}
    </ul>
  )
}
