import type { Report } from '../types'
import type { Lesson } from './useLessonSound'

interface Props {
  lesson: Lesson
  /** Its world is not on screen yet */
  waiting: boolean
  report: Report | null
  /** The sound is missing or did not play */
  failed: boolean
}

/** The words of the sound: in the lesson's language, and in English. data-follow = moves along with the sound. */
export default function Captions({ lesson, waiting, report, failed }: Props) {
  const heard = report?.[`heard_${lesson}`]
  return (
    <div className="captions" inert={waiting}>
      <p className="captions-name">
        <b>Telugu lesson</b>, {lesson === 'before' ? 'before the fix' : 'after the fix'}
      </p>
      <div role="status">{failed ? <p>No audio for this one</p> : !report && <p>Getting the lesson…</p>}</div>
      {report && heard && (
        <div className="captions-words">
          <div lang={report.language} tabIndex={0} role="group" aria-label="Captions, Telugu" data-follow>{heard.content.text}</div>
          {heard.content.en && <div lang="en" tabIndex={0} role="group" aria-label="Captions, English" data-follow>{heard.content.en}</div>}
        </div>
      )}
    </div>
  )
}

/** Both boxes show the words that are about being spoken now. It leaves a box alone while the visitor reads in it. */
export function followSound(part: number) {
  for (const box of document.querySelectorAll<HTMLElement>('.captions [data-follow]'))
    if (!box.matches(':hover, :focus')) {
      const line = parseFloat(getComputedStyle(box).lineHeight)
      // Whole lines only, so no line is cut in half.
      box.scrollTop = Math.round((part * box.scrollHeight - box.clientHeight / 2) / line) * line
    }
}
