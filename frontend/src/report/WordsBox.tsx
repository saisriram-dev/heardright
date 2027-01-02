import type { Planted } from './plant'

/** A text box that grows with its words. The changed words of a planted mistake get a marigold background. */
export default function WordsBox({
  id,
  describedBy,
  lang,
  text,
  parts,
  readOnly,
  onText,
}: {
  id: string
  describedBy: string
  lang: string
  text: string
  /** null = nothing to mark */
  parts: Planted['parts'] | null
  readOnly: boolean
  onText: (text: string) => void
}) {
  return (
    <div className="words-box" lang={lang}>
      <div aria-hidden="true">
        {parts ? parts.map(({ words, changed }, i) => (changed ? <mark key={i}>{words}</mark> : <span key={i}>{words}</span>)) : text}
        {/* keeps an empty last line as tall as the others */}
        {'\u200b'}
      </div>
      <textarea
        id={id}
        aria-describedby={describedBy}
        lang={lang}
        spellCheck={false}
        value={text}
        readOnly={readOnly}
        onChange={(event) => onText(event.target.value)}
      />
    </div>
  )
}
