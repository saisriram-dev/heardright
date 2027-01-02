import type { StepName } from '../types'

/** name = who does what. doing = shown only while the step runs and the backend has not said anything yet. */
export const STEPS: Record<StepName, { name: string; doing: string }> = {
  read_page: {
    name: 'Reader reads the page',
    doing: 'It finds the text, figures and tables, in reading order.',
  },
  write_exam: {
    name: 'Examiner writes an exam',
    doing: 'It sees the whole page and writes questions about it.',
  },
  check_exam: {
    name: 'Sighted checker and Guesser test the exam',
    doing: 'Questions that are unclear, or that anyone could guess, get dropped.',
  },
  listen_before: {
    name: 'Listener takes the exam',
    doing: 'It never sees the page. It gets only the words a screen reader would say.',
  },
  describe: {
    name: 'Describer describes the figures',
    doing: 'It sees the figures. It never sees the exam.',
  },
  listen_after: {
    name: 'Listener takes the exam again',
    doing: 'Same exam, still no picture. This time the figures have descriptions.',
  },
  speak: {
    name: 'The lesson is read aloud',
    doing: 'A voice records the lesson before and after the fix.',
  },
}
