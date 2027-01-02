import type {
  Health,
  HumanResult,
  Report,
  ReportListItem,
  RetestRequest,
  RetestResult,
  Run,
  Stats,
} from './types'

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')
const USE_MOCK = import.meta.env.VITE_USE_MOCK === '1'

/** Its message is always a plain sentence that can go straight on the screen. */
export class ApiError extends Error {
  /** The HTTP status, or 0 when the server could not be reached. */
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// The free server sleeps. If nothing has answered after 4 seconds, WakingNotice tells the visitor.

const SLOW_AFTER_MS = 4000
let hasAnswered = false
let waiting = 0
let timer: ReturnType<typeof setTimeout> | undefined
let waking = false
const listeners = new Set<() => void>()

function setWaking(value: boolean) {
  if (waking === value) return
  waking = value
  listeners.forEach((tell) => tell())
}

export function isWaking(): boolean {
  return waking
}

export function onWakingChange(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  waiting += 1
  if (!hasAnswered && timer === undefined) timer = setTimeout(() => setWaking(true), SLOW_AFTER_MS)
  try {
    const response = await fetch(API_URL + path, init)
    hasAnswered = true
    return response
  } finally {
    waiting -= 1
    if (hasAnswered || waiting === 0) {
      clearTimeout(timer)
      timer = undefined
      setWaking(false)
    }
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  if (!API_URL) throw new ApiError('The server address is missing. Set VITE_API_URL in frontend/.env.local.', 0)
  let response: Response
  try {
    response = await send(path, init)
  } catch {
    throw new ApiError("We can't reach the server. Check your internet and try again.", 0)
  }
  const body: unknown = await response.json().catch(() => undefined)
  if (!response.ok || body === undefined) {
    const said = (body as { error?: unknown } | null | undefined)?.error
    throw new ApiError(typeof said === 'string' ? said : 'The server had a problem. Please try again.', response.status)
  }
  return body as T
}

function postJson<T>(path: string, body: unknown, adminKey?: string): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (adminKey) headers['X-Admin-Key'] = adminKey
  return call<T>(path, { method: 'POST', headers, body: JSON.stringify(body) })
}

// Mock mode: VITE_USE_MOCK=1 reads contract/sample_report.json and never calls the backend.

async function mockReport(): Promise<Report> {
  const file = await import('../../contract/sample_report.json')
  return file.default as unknown as Report
}

async function mockReportById(id: string): Promise<Report> {
  const report = await mockReport()
  if (report.id !== id) throw new ApiError(`There is no report called ${id} in the sample data.`, 404)
  return report
}

function notInMock(): never {
  throw new ApiError('This needs the real server. Sample data is switched on right now.', 503)
}

// One function per call in contract/API_CONTRACT.md.

export async function getHealth(): Promise<Health> {
  if (USE_MOCK) return { ok: true, gemini: false, sarvam: false, cache_only: true, missing_keys: [] }
  return call('/api/health')
}

export async function getStats(): Promise<Stats> {
  if (USE_MOCK) {
    return {
      pages_tested: 0,
      avg_before: null,
      avg_after: null,
      planted_mistakes: null,
      planted_caught: null,
      human: null,
    }
  }
  return call('/api/stats')
}

export async function getReports(): Promise<ReportListItem[]> {
  if (USE_MOCK) {
    const report = await mockReport()
    return [
      {
        id: report.id,
        title: report.source.title,
        language: report.language,
        class_level: report.class_level,
        before: report.scores.before,
        after: report.scores.after,
        status_before: report.status_before,
        status_after: report.status_after,
        page_image_url: report.page_image_url,
        is_sample: report.is_sample,
      },
    ]
  }
  return call('/api/reports')
}

export async function getReport(id: string): Promise<Report> {
  if (USE_MOCK) return mockReportById(id)
  return call(`/api/reports/${encodeURIComponent(id)}`)
}

export interface NewRun {
  file: File
  /** PDFs only */
  page?: number
  language: string
  class_level: number
  title: string
  i_may_use_this: boolean
}

/** Uploads are off for now: this fails with the backend's own sentence. Show that sentence. */
export async function startRun(wanted: NewRun): Promise<Run> {
  if (USE_MOCK) notInMock()
  const form = new FormData()
  form.set('file', wanted.file)
  if (wanted.page !== undefined) form.set('page', String(wanted.page))
  form.set('language', wanted.language)
  form.set('class_level', String(wanted.class_level))
  form.set('title', wanted.title)
  form.set('i_may_use_this', String(wanted.i_may_use_this))
  return call('/api/runs', { method: 'POST', body: form })
}

export async function getRun(id: string): Promise<Run> {
  if (USE_MOCK) notInMock()
  return call(`/api/runs/${encodeURIComponent(id)}`)
}

/** adminKey is typed by the teacher, and only needed with keep: true. Never write it in the code. */
export async function retest(id: string, wanted: RetestRequest, adminKey?: string): Promise<RetestResult> {
  if (USE_MOCK) notInMock()
  return postJson(`/api/reports/${encodeURIComponent(id)}/retest`, wanted, adminKey)
}

/** adminKey is typed by the teacher. Never write it in the code. */
export async function approve(id: string, blockId: string, adminKey: string): Promise<Report> {
  if (USE_MOCK) notInMock()
  return postJson(`/api/reports/${encodeURIComponent(id)}/approve`, { block_id: blockId }, adminKey)
}

export async function getListening(reportId: string): Promise<HumanResult | null> {
  if (USE_MOCK) return null
  return call(`/api/listening/${encodeURIComponent(reportId)}`)
}

// These two calls are web pages, not data, so they are addresses to link to.

export function lessonHtmlUrl(id: string): string {
  return `${API_URL}/api/reports/${encodeURIComponent(id)}/lesson.html`
}

/** The real size in bytes. It downloads the page, because the server does not say the size beforehand. */
export async function getLessonSize(id: string): Promise<number> {
  const response = await fetch(lessonHtmlUrl(id))
  if (!response.ok) throw new ApiError("The lesson didn't load.", response.status)
  return (await response.blob()).size
}

export function listenPageUrl(code: string): string {
  return `${API_URL}/listen/${encodeURIComponent(code)}`
}

/** Use for page_image_url and audio_url. /mock/ files live in this website, other "/" addresses on the backend. */
export function fileUrl(address: string): string {
  return address.startsWith('/') && !address.startsWith('/mock/') ? API_URL + address : address
}
