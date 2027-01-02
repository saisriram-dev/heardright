// A fake backend, used ONLY by these tests. It answers inside the test browser, so the website has no fake code in it.
// Nothing here reaches the real backend: a call the fake does not know is stopped and fails the test.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

export const SITE = process.env.SITE ?? 'http://localhost:5173'
export const SAMPLE_PNG = fileURLToPath(new URL('../../contract/sample-page.png', import.meta.url))
const sample = JSON.parse(readFileSync(new URL('../../contract/sample_report.json', import.meta.url), 'utf8'))

export const DETAILS = [
  'Read the page: 5 blocks, 2 of them figures.',
  'Wrote 12 questions.',
  'Kept 7 of 12 questions. Dropped 3 that anyone could guess, 2 that the page does not answer clearly.',
  'Without descriptions, the Listener got 1 of 7 questions right.',
  'Described 2 figures.',
  'With descriptions, the Listener got 6 of 7 questions right.',
  'Made audio of the lesson before and after.',
]
const NAMES = ['read_page', 'write_exam', 'check_exam', 'listen_before', 'describe', 'listen_after', 'speak']
export const ID = 'up-00000000000000000000000000000000'

/** finished = how many steps are done. The next one is running. */
export function run(finished, state = 'running', more = {}) {
  return {
    id: ID,
    state,
    report_id: state === 'done' ? ID : null,
    error: null,
    steps: NAMES.map((name, i) => ({
      name,
      state: i < finished ? 'done' : i === finished && state !== 'queued' ? (state === 'failed' ? 'failed' : 'running') : 'waiting',
      detail: i < finished ? DETAILS[i] : '',
    })),
    ...more,
  }
}

export function report(more = {}, scores = {}) {
  return { ...sample, id: ID, is_sample: false, ...more, scores: { ...sample.scores, ...scores } }
}

export function listItem(from) {
  const { id, source, language, class_level, scores, status_before, status_after, page_image_url, is_sample } = from
  return { id, title: source.title, language, class_level, before: scores.before, after: scores.after, status_before, status_after, page_image_url, is_sample }
}

export const openBrowser = () => chromium.launch({ channel: process.env.BROWSER ?? 'chrome' })

/** A fresh visitor with their own fake backend. Change fake.run or fake.refuse while a test is going. */
export async function visit(browser, { width = 1440, height = 900, reducedMotion = 'no-preference' } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, reducedMotion })
  const page = await context.newPage()
  page.setDefaultTimeout(15000)
  const fake = { run: null, reports: [sample], refuse: null, runProblem: null, uploads: [], asked: [], retests: [], approvals: [], retest: null, approve: null, listening: null, lesson: null, stats: { pages_tested: 0, avg_before: null, avg_after: null, planted_mistakes: null, planted_caught: null, human: null }, sound: null, unknown: [], errors: [] }
  page.on('pageerror', (error) => fake.errors.push(String(error)))

  const ours = new URL(SITE).origin
  await context.route((url) => url.origin !== ours && url.protocol.startsWith('http'), async (route) => {
    const request = route.request()
    const { pathname } = new URL(request.url())
    const send = (body, status = 200) =>
      route.fulfill({ status, json: body, headers: { 'access-control-allow-origin': '*' } })
    if (pathname === '/api/reports') return send(fake.reports.map(listItem))
    const wanted = pathname.match(/^\/api\/reports\/([^/]+)$/)?.[1]
    if (wanted) {
      const found = fake.reports.find((one) => one.id === wanted)
      return found ? send(found) : send({ error: `There is no report called ${wanted}.` }, 404)
    }
    // retest, approve and lesson are functions or values that the test sets. Nothing here decides if a mistake is caught.
    const [, id, call] = pathname.match(/^\/api\/reports\/([^/]+)\/(retest|approve|lesson\.html)$/) ?? []
    if (request.method() === 'OPTIONS')
      return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } })
    if (call === 'retest' || call === 'approve') {
      const asked = { id, ...request.postDataJSON(), key: request.headers()['x-admin-key'] }
      fake[call === 'retest' ? 'retests' : 'approvals'].push(asked)
      const { status = 200, body } = await fake[call](asked)
      return send(body, status)
    }
    if (call === 'lesson.html')
      return fake.lesson === null
        ? send({ error: 'There is no such file.' }, 404)
        : route.fulfill({ body: fake.lesson, contentType: 'text/html', headers: { 'access-control-allow-origin': '*' } })
    if (pathname === '/api/stats') return send(fake.stats)
    if (pathname.startsWith('/audio/'))
      return route.fulfill({ status: fake.sound ? 200 : 404, body: fake.sound ?? '', contentType: 'audio/wav', headers: { 'access-control-allow-origin': '*' } })
    if (pathname.startsWith('/api/listening/')) return send(fake.listening)
    if (pathname === '/api/runs' && request.method() === 'POST') {
      fake.uploads.push(request.postDataBuffer()?.toString('latin1') ?? '')
      return fake.refuse ? send({ error: fake.refuse.error }, fake.refuse.status) : send(fake.run)
    }
    if (pathname === `/api/runs/${ID}`) {
      fake.asked.push(Date.now())
      if (fake.runProblem === 'offline') return route.abort()
      return fake.runProblem ? send({ error: fake.runProblem }, 404) : send(fake.run)
    }
    fake.unknown.push(`${request.method()} ${request.url()}`)
    return route.abort()
  })
  return { page, context, fake }
}

export async function fillForm(page, { file = SAMPLE_PNG, title = 'Hare and tortoise', language = 'Telugu', level = '9' } = {}) {
  await page.locator('#file').setInputFiles(file)
  await page.getByLabel('Lesson title').fill(title)
  await page.getByRole('radio', { name: new RegExp(language) }).check()
  await page.getByRole('radio', { name: level, exact: true }).check()
  await page.getByRole('checkbox').check()
}

/** Set SHOTS to a folder to get pictures. */
export const shoot = (page, name, fullPage = true) =>
  process.env.SHOTS ? page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage }) : undefined
