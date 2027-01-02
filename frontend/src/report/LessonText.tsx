import type { Bilingual } from '../types'

/** The lesson's own language big, English small under it. No English line when it is empty or only a copy. */
export default function LessonText({
  words,
  lang,
  className = '',
  enClassName = 'mt-1',
}: {
  words: Bilingual
  lang: string
  className?: string
  enClassName?: string
}) {
  return (
    <>
      <span lang={lang} className={`block whitespace-pre-line ${className}`}>
        {words.text}
      </span>
      {words.en.trim() && words.en !== words.text && (
        <span lang="en" className={`en block font-normal whitespace-pre-line ${enClassName}`}>
          {words.en}
        </span>
      )}
    </>
  )
}
