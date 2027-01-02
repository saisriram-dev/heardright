// Plants ONE mistake in a description, in any language: it changes a number or swaps two point letters.
// It never looks at the exam, so it cannot pick a mistake that is easy to catch.
// The same words always give the same mistakes in the same order, so their answers can be saved beforehand.

export interface Planted {
  text: string
  /** The new words in pieces, so the screen can mark the changed ones. */
  parts: { words: string; changed: boolean }[]
  /** What changed, for the screen and for screen readers. */
  says: string
}

// A digit in any script. Not the 1 in "t1", because that is a name.
const NUMBER = /(?<![A-Za-z\u0370-\u03ff_\p{Nd}]|\p{Nd}[.,])\p{Nd}+(?:[.,]\p{Nd}+)*/gu
// One capital on its own, as points on a graph are named in every script. Not a unit, as in "5 V" or "°C".
const POINT = /(?<![A-Za-z\p{Nd}₀-₉°]|\p{Nd}\s)[A-Z](?![A-Za-z\p{Nd}₀-₉])/gu
const AXES = ['X', 'Y']

/** turn = how often the button was pressed before, so the next press plants another mistake. null = nothing to change. */
export function plant(text: string, turn: number): Planted | null {
  const numbers = middleFirst([...text.matchAll(NUMBER)].filter(([number]) => wholePart(number).length <= 9))
  const letters = [...new Set([...text.matchAll(POINT)].map(([letter]) => letter))].filter((letter) => !AXES.includes(letter))
  const pairs = middleFirst(letters.slice(1).map((letter, i) => [letters[i], letter]))

  const mistakes: (() => Planted)[] = []
  for (let i = 0; i < Math.max(numbers.length, pairs.length); i++) {
    if (i < numbers.length) mistakes.push(() => changeNumber(text, numbers[i]))
    if (i < pairs.length) mistakes.push(() => swap(text, pairs[i]))
  }
  return mistakes.length > 0 ? mistakes[turn % mistakes.length]() : null
}

/** Descriptions begin with the axes. What the figure shows is in the middle. */
function middleFirst<T>(all: T[]): T[] {
  const middle = Math.floor(all.length / 2)
  return [...all.slice(middle), ...all.slice(0, middle)]
}

function changeNumber(text: string, found: RegExpExecArray): Planted {
  const old = found[0]
  const changed = bigger(old)
  return {
    ...fromParts([
      { words: text.slice(0, found.index), changed: false },
      { words: changed, changed: true },
      { words: text.slice(found.index + old.length), changed: false },
    ]),
    says: `We changed one number: ${old} is now ${changed}.`,
  }
}

function swap(text: string, [one, other]: string[]): Planted {
  const parts: Planted['parts'] = []
  let from = 0
  for (const { 0: letter, index } of text.matchAll(POINT)) {
    if (letter !== one && letter !== other) continue
    parts.push({ words: text.slice(from, index), changed: false }, { words: letter === one ? other : one, changed: true })
    from = index + 1
  }
  parts.push({ words: text.slice(from), changed: false })
  return { ...fromParts(parts), says: `We swapped two letters: every ${one} is now ${other}, and every ${other} is now ${one}.` }
}

function fromParts(parts: Planted['parts']) {
  return { text: parts.map((part) => part.words).join(''), parts: parts.filter((part) => part.words) }
}

const wholePart = (number: string) => number.match(/^\p{Nd}+/u)![0]

/** About half more, and at least 2 more. It keeps the script of the digits and what comes after the point. */
function bigger(number: string): string {
  const whole = wholePart(number)
  const zero = zeroOf(whole.codePointAt(0)!)
  const value = Number([...whole].map((digit) => digit.codePointAt(0)! - zero).join(''))
  const more = String(value + Math.max(2, Math.round(value / 2))).padStart([...whole].length, '0')
  return [...more].map((digit) => String.fromCodePoint(zero + Number(digit))).join('') + number.slice(whole.length)
}

/** Every script keeps its ten digits side by side, so the lowest one is its zero. */
function zeroOf(digit: number): number {
  let zero = digit
  while (digit - zero < 9 && /\p{Nd}/u.test(String.fromCodePoint(zero - 1))) zero -= 1
  return zero
}
