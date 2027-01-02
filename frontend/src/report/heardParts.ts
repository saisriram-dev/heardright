import type { Bilingual, Block, Heard, Report } from '../types'

export type View = 'before' | 'after'

export interface HeardPart {
  block: Block
  words: Bilingual
  /** true = a figure with no description at all. This is the black block. */
  hole: boolean
}

/**
 * Cuts what she hears into one part for each block.
 * The word a screen reader says for a picture has no field of its own. So we find the words we do know,
 * in order, and whatever is left over is what she hears at the figure.
 * Gives null when the words don't line up. Then the screen shows them in one piece.
 */
export function heardParts(report: Report, view: View): HeardPart[] | null {
  const heard: Heard | null = view === 'before' ? report.heard_before : report.heard_after
  if (!heard) return null
  const blocks = [...report.blocks].sort((a, b) => a.order - b.order)

  const described = (block: Block) =>
    view === 'after'
      ? report.fixes.find((fix) => fix.block_id === block.id && fix.description.text.trim())?.description
      : undefined

  const known = (key: keyof Bilingual) =>
    blocks.map((block): Known => {
      if (block.type !== 'figure') return { words: block.content[key].trim(), figure: false }
      const description = described(block)
      return { words: (description ? description[key] : (block.existing_alt ?? '')).trim(), figure: true }
    })

  const text = cut(heard.content.text, known('text'))
  if (!text) return null
  const en = cut(heard.content.en, known('en'))
  return blocks.map((block, i) => ({
    block,
    words: { text: text[i], en: en?.[i] ?? '' },
    hole: block.type === 'figure' && !block.existing_alt?.trim() && !described(block),
  }))
}

/** What she gets at one figure. hole = no description. Its text is the word for "image", or empty when we can't tell. */
export function figureWords(report: Report, figure: Block, view: View): { text: string; hole: boolean } {
  // Nothing was heard after the fix yet: then it is still as before.
  const heard: View = view === 'after' && report.heard_after ? 'after' : 'before'
  const part = heardParts(report, heard)?.find(({ block }) => block.id === figure.id)
  if (part) return { text: part.words.text, hole: part.hole }
  const fix = heard === 'after' ? report.fixes.find(({ block_id }) => block_id === figure.id) : undefined
  const text = fix?.description.text.trim() || figure.existing_alt?.trim() || ''
  return { text, hole: !text }
}

interface Known {
  words: string
  figure: boolean
}

function cut(heard: string, known: Known[]): string[] | null {
  const parts = known.map(() => '')
  let from = 0
  let unknown: number[] = []

  /** Shares the words between two known places among the figures that stand there. */
  const fill = (leftover: string): boolean => {
    const lines = leftover.split('\n').map((line) => line.trim()).filter(Boolean)
    const figures = unknown
    unknown = []
    if (lines.length === 0) return true
    if (figures.length === 1) parts[figures[0]] = lines.join('\n')
    else if (figures.length === lines.length) figures.forEach((place, i) => (parts[place] = lines[i]))
    else return false
    return true
  }

  for (const [i, { words, figure }] of known.entries()) {
    const at = words ? find(heard, words, from) : -1
    if (at < 0) {
      if (figure) unknown.push(i)
      else if (words) return null
      continue
    }
    if (!fill(heard.slice(from, at))) return null
    parts[i] = words
    from = at + words.length
  }
  return fill(heard.slice(from)) ? parts : null
}

/** Real reports start each block on a new line, so look there first. The sample only has spaces. */
function find(heard: string, words: string, from: number): number {
  const rest = heard.slice(from)
  const next = from + rest.length - rest.trimStart().length
  if (heard.startsWith(words, next)) return next
  const newLine = heard.indexOf('\n' + words, from)
  return newLine >= 0 ? newLine + 1 : heard.indexOf(words, from)
}
