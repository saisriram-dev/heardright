import { Fragment } from 'react'
import type { Report } from '../types'
import AudioPlayer from './AudioPlayer'
import { heardParts, type HeardPart, type View } from './heardParts'
import LessonText from './LessonText'

const LARGE = 'text-[1.3rem] leading-[1.55]'

/** A figure stands on its own. The text between two figures goes on one sheet. */
function inPieces(parts: HeardPart[]): HeardPart[][] {
  const pieces: HeardPart[][] = []
  for (const part of parts.filter(({ words }) => words.text)) {
    const last = pieces.at(-1)
    if (last && part.block.type !== 'figure' && last[0].block.type !== 'figure') last.push(part)
    else pieces.push([part])
  }
  return pieces
}

export default function HearsTab({ report, view }: { report: Report; view: View }) {
  const heard = view === 'before' ? report.heard_before : report.heard_after
  if (!heard) return <p className="plate w-fit text-2xl font-bold">Not measured yet</p>
  const parts = heardParts(report, view)
  const player = <AudioPlayer key={heard.audio_url} heard={heard} />
  const pieces = parts ? inPieces(parts) : []

  return (
    <div key={view} className="appear space-y-5">
      {pieces.length === 0 && (
        <>
          {player}
          <p className="paper">
            <LessonText words={heard.content} lang={report.language} className={LARGE} enClassName="mt-3" />
          </p>
        </>
      )}
      {pieces.map((piece, i) => (
        <Fragment key={piece[0].block.id}>
          {piece[0].hole ? (
            <Hole words={piece[0].words} lang={report.language} />
          ) : (
            <div className="paper space-y-4">
              {piece.map(({ block, words }) => (
                <p key={block.id}>
                  <LessonText
                    words={words}
                    lang={report.language}
                    className={`${LARGE} ${block.type === 'figure' ? 'font-semibold' : ''}`}
                    enClassName="mt-2"
                  />
                </p>
              ))}
            </div>
          )}
          {i === 0 && player}
        </Fragment>
      ))}
    </div>
  )
}

/** A figure nobody described: one word in the dark. */
function Hole({ words, lang }: { words: HeardPart['words']; lang: string }) {
  return (
    <div className="void">
      <p lang={lang} className="void-word">
        {words.text}
      </p>
      <p className="plate py-2">
        {words.en.trim() && words.en !== words.text && <span lang="en">“{words.en}.” </span>}
        That is all she hears for this figure.
      </p>
    </div>
  )
}
