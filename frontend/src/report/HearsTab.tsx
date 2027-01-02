import type { Report } from '../types'
import AudioPlayer from './AudioPlayer'
import { heardParts, type View } from './heardParts'
import LessonText from './LessonText'

const LARGE = 'text-[1.75rem] leading-[1.55]'

export default function HearsTab({ report, view }: { report: Report; view: View }) {
  const heard = view === 'before' ? report.heard_before : report.heard_after
  if (!heard) return <p className="text-2xl font-bold">Not measured yet</p>
  const parts = heardParts(report, view)

  return (
    <div key={view} className="appear">
      <AudioPlayer key={heard.audio_url} heard={heard} />
      <div className="mt-8 space-y-8">
        {parts ? (
          parts
            .filter((part) => part.words.text)
            .map(({ block, words, hole }) => {
              if (hole) {
                return (
                  <div key={block.id}>
                    <p className="bg-ink px-6 py-14 text-center text-paper">
                      <LessonText words={words} lang={report.language} className="hole-word" enClassName="mt-4" />
                    </p>
                    <p className="mt-3 font-bold">That is all she hears for this figure.</p>
                  </div>
                )
              }
              return (
                <p key={block.id} className={block.type === 'figure' ? 'border-8 border-ink p-6' : ''}>
                  <LessonText words={words} lang={report.language} className={LARGE} enClassName="mt-3" />
                </p>
              )
            })
        ) : (
          <p>
            <LessonText words={heard.content} lang={report.language} className={LARGE} enClassName="mt-3" />
          </p>
        )}
      </div>
    </div>
  )
}
