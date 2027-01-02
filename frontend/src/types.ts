// Same shapes and names as contract/models.py. Do not rename fields.

export type Kind = 'number' | 'comparison' | 'shape' | 'label' | 'position' | 'text'
export type BlockType = 'text' | 'figure' | 'table' | 'question'
export type DropReason = 'guessable' | 'unclear' | 'repeat' | 'drawing'

/** text = the lesson's own language. en = English, and it can be empty. */
export interface Bilingual {
  text: string
  en: string
}

export interface Source {
  title: string
  url: string
  licence: string
  credit: string
  page: number
}

export interface Learner {
  id: string
  name: string
  barrier: string
}

export interface Block {
  id: string
  type: BlockType
  order: number
  /** x0, y0, x1, y1, each 0 to 1 of the page */
  box: [number, number, number, number]
  content: Bilingual
  existing_alt: string | null
}

export interface Attempt {
  /** One per vote. 0 to 3 = option, 4 = "The lesson doesn't say" */
  choices: number[]
  passed: boolean
}

export interface Question {
  id: string
  ask: Bilingual
  options: [Bilingual, Bilingual, Bilingual, Bilingual]
  /** 0 to 3 */
  answer: number
  /** The block id this question depends on */
  about: string
  kind: Kind
  written_by: 'book' | 'ai'
  kept: boolean
  dropped_because: DropReason | null
  before: Attempt | null
  after: Attempt | null
}

/** Exactly what reaches the learner's ears. */
export interface Heard {
  content: Bilingual
  audio_url: string | null
  seconds: number | null
}

export interface Fix {
  block_id: string
  description: Bilingual
  words: number
  tries: number
  state: 'proposed' | 'approved' | 'edited'
}

export interface Scores {
  asked: number
  kept: number
  dropped_guessable: number
  dropped_unclear: number
  /** 0 to 100 */
  before: number
  after: number | null
}

export interface HumanArm {
  people: number
  correct: number
  total: number
  /** Worked out by the backend */
  score: number
}

export interface HumanResult {
  before: HumanArm
  after: HumanArm
  note: string
}

export interface Report {
  id: string
  /** true = hand-made example. The screen must show the "Sample data" banner. */
  is_sample: boolean
  created_at: string
  language: string
  /** This page in other languages: language code to report id */
  same_page_in: Record<string, string>
  class_level: number
  learner: Learner
  source: Source
  page_image_url: string
  pass_mark: number
  blocks: Block[]
  exam: Question[]
  heard_before: Heard
  heard_after: Heard | null
  fixes: Fix[]
  scores: Scores
  human: HumanResult | null
  models_used: Record<string, string>
  /** Worked out by the backend */
  status_before: 'pass' | 'fail'
  /** Worked out by the backend */
  status_after: 'pass' | 'fail' | null
}

export type StepName =
  | 'read_page'
  | 'write_exam'
  | 'check_exam'
  | 'listen_before'
  | 'describe'
  | 'listen_after'
  | 'speak'

export interface Step {
  name: StepName
  state: 'waiting' | 'running' | 'done' | 'failed'
  detail: string
}

export interface Run {
  id: string
  state: 'queued' | 'running' | 'done' | 'failed'
  steps: Step[]
  report_id: string | null
  error: string | null
}

export interface RetestRequest {
  block_id: string
  description: string
  /** false = just try it, do not save. true needs the admin key. */
  keep: boolean
}

export interface RetestResult {
  score: number
  /** Question ids that passed before this edit and fail now */
  broken: string[]
  repaired: string[]
  attempts: Record<string, Attempt>
}

/** null means not measured yet. Say "Not measured yet", never invent a number. These are Telugu pages only, so say "Telugu pages". */
export interface Stats {
  pages_tested: number
  avg_before: number | null
  avg_after: number | null
  planted_mistakes: number | null
  planted_caught: number | null
  human: HumanResult | null
}

// The two shapes below are not in models.py. They come from contract/API_CONTRACT.md.

export interface Health {
  ok: boolean
  gemini: boolean
  sarvam: boolean
  cache_only: boolean
  /** Names only, never values */
  missing_keys: string[]
}

export interface ReportListItem {
  id: string
  title: string
  language: string
  class_level: number
  before: number
  after: number | null
  status_before: 'pass' | 'fail'
  status_after: 'pass' | 'fail' | null
  page_image_url: string
  is_sample: boolean
}
