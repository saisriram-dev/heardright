import type { RetestResult } from '../types'

const questions = (count: number) => `${count} ${count === 1 ? 'question' : 'questions'}`

/** Only what the backend says: broken, repaired and attempts. A question that failed before and still fails is not broken. */
export function retestWords(result: RetestResult, planted: boolean): { headline: string; more: string[] } {
  const { broken, repaired, attempts } = result
  const stillWrong = Object.keys(attempts).filter((id) => !attempts[id].passed && !broken.includes(id)).length
  const more: string[] = []
  if (repaired.length > 0) more.push(`${questions(repaired.length)} repaired: wrong with the saved words, right now.`)
  if (stillWrong > 0) more.push(`${questions(stillWrong)} still wrong, as with the saved words.`)

  if (broken.length > 0) return { headline: `${questions(broken.length)} broke`, more }
  if (Object.keys(attempts).length === 0)
    return { headline: 'Nothing broke', more: ["The exam has no question about this figure, so it can't notice a mistake here."] }
  return { headline: planted ? 'Nothing broke. Our exam missed this one.' : 'Nothing broke', more }
}

export function cardWords(id: string, { broken, repaired, attempts }: RetestResult): string {
  if (broken.includes(id)) return 'Broke'
  if (repaired.includes(id)) return 'Repaired'
  return attempts[id].passed ? 'Still right' : 'Still wrong'
}
