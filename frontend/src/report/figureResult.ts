import type { Question } from '../types'
import type { View } from './heardParts'

export interface FigureResult {
  state: 'pass' | 'fail' | 'unknown'
  words: string
}

/** Red if any kept question about this figure fails, green if all pass. */
export function figureResult(exam: Question[], blockId: string, view: View): FigureResult {
  const attempts = exam.filter((q) => q.kept && q.about === blockId).map((q) => q[view])
  if (attempts.length === 0) return { state: 'unknown', words: 'No questions' }
  if (attempts.includes(null)) return { state: 'unknown', words: 'Not measured yet' }
  const wrong = attempts.filter((attempt) => !attempt?.passed).length
  return wrong > 0
    ? { state: 'fail', words: `${wrong} of ${attempts.length} wrong` }
    : { state: 'pass', words: attempts.length === 1 ? '1 of 1 right' : `All ${attempts.length} right` }
}
