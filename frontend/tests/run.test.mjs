// The dev server must be running on port 5173. Then: npm test
import assert from 'node:assert/strict'
import { after, before, describe, it } from 'node:test'
import { DETAILS, fillForm, ID, openBrowser, report, run, shoot, SITE, visit } from './fake.mjs'

const PAUSED = 'New uploads are paused right now. The demo reports still work.'
let browser
before(async () => void (browser = await openBrowser()))
after(() => browser.close())

function test(name, options, work) {
  it(name, async () => {
    const visitor = await visit(browser, options)
    try {
      await work(visitor)
      assert.deepEqual(visitor.fake.unknown, [], 'calls the fake does not know')
      assert.deepEqual(visitor.fake.errors, [], 'errors in the page')
    } finally {
      await visitor.context.close()
    }
  })
}

const step = (page, name) => page.locator(`[data-step=${name}]`)
const darkness = (page) => page.locator('.page-dark').evaluate((box) => Number(getComputedStyle(box).opacity))
async function upload({ page, fake }, options) {
  fake.run ??= run(0)
  await page.goto(`${SITE}/app`)
  await fillForm(page, options)
  await page.getByRole('button', { name: 'Test this page' }).click()
  await page.waitForURL(`**/run/${ID}`)
}
async function noSidewaysScroll(page) {
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
  assert.ok(content <= screen, `page is ${content} wide on a ${screen} screen`)
}

describe('HeardRight /app and /run with a fake server', { concurrency: 4 }, () => {
  test('cards: sample is marked, real ones appear by themselves, credit only if there is one', {}, async ({ page, fake }) => {
    await page.goto(`${SITE}/app`)
    const card = page.locator('#ready li')
    await card.getByText('Sample data').waitFor()
    await card.getByText('Credit: HeardRight starter kit').waitFor()
    const source = { ...fake.reports[0].source, credit: '', title: 'A real page' }
    fake.reports = [report({ id: 'clix-test', source })]
    await page.reload()
    await card.getByText('A real page').waitFor()
    await page.waitForLoadState('networkidle')
    assert.equal(await card.getByText('Sample data').count(), 0)
    assert.equal(await card.getByText('Credit').count(), 0)
    await card.getByRole('link').click()
    await page.waitForURL('**/report/clix-test')
  })

  test('form: every mistake is next to its field', {}, async ({ page, fake }) => {
    await page.goto(`${SITE}/app`)
    await page.getByText('Tamil (not tested yet)').waitFor()
    const send = page.getByRole('button', { name: 'Test this page' })
    await send.click()
    for (const field of ['file', 'title', 'language', 'class_level', 'allowed'])
      await page.locator(`#${field}-mistake`).waitFor()
    assert.equal(await page.evaluate(() => document.activeElement.id), 'file')
    await shoot(page, 'mistakes')
    const pdf = (buffer) => ({ name: 'book.pdf', mimeType: 'application/pdf', buffer })
    await fillForm(page, { file: pdf(Buffer.alloc(10_000_001, 1)), title: 'x'.repeat(201) })
    await send.click()
    assert.match(await page.locator('#file-mistake').innerText(), /10\.1 MB\. The limit is 10 MB/)
    assert.match(await page.locator('#title-mistake').innerText(), /201 letters/)
    await page.locator('#page-mistake').waitFor()
    assert.equal(fake.uploads.length, 0)
    await fillForm(page, { file: pdf(Buffer.from('%PDF-1.4')) })
    await page.getByLabel('Page number').fill('200')
    fake.refuse = { status: 400, error: 'Page 200 does not exist. This file has 104 pages.' }
    await send.click()
    await page.locator('#page-mistake', { hasText: fake.refuse.error }).waitFor()
  })

  test('503: the backend sentence, a link to ready pages, and nothing typed is lost', {}, async ({ page, fake }) => {
    fake.refuse = { status: 503, error: PAUSED }
    await page.goto(`${SITE}/app`)
    await fillForm(page)
    await page.getByRole('button', { name: 'Test this page' }).click()
    await page.getByRole('alert').getByText(PAUSED, { exact: true }).waitFor()
    await shoot(page, '503')
    await page.getByRole('link', { name: 'Open a ready page' }).click()
    await page.waitForFunction(() => document.activeElement?.id === 'ready')
    assert.equal(await page.getByLabel('Lesson title').inputValue(), 'Hare and tortoise')
    assert.equal(await page.locator('#file-name').innerText(), 'sample-page.png')
    assert.equal(await page.locator('input:checked').count(), 3)
  })

  test('success: real sentences, black while listening, result, report', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.run = run(0, 'queued')
    await upload(visitor)
    const sent = fake.uploads[0]
    for (const [name, value] of [['language', 'te'], ['class_level', '9'], ['title', 'Hare and tortoise'], ['i_may_use_this', 'true']])
      assert.ok(sent.includes(`name="${name}"\r\n\r\n${value}\r\n`), name)
    await page.getByText('waiting for its turn').waitFor()
    assert.equal(await page.evaluate(() => scrollY), 0, 'it opens at the top')
    for (let done = 0; done < 7; done++) {
      fake.run = run(done)
      const name = fake.run.steps[done].name
      await page.locator(`[data-step=${name}][data-state=running]`).waitFor()
      if (done) await step(page, fake.run.steps[done - 1].name).getByText(DETAILS[done - 1], { exact: true }).waitFor()
      const listens = name.startsWith('listen')
      assert.equal(await page.locator('.page-dark').getAttribute('data-dark'), String(listens))
      if (name === 'listen_before') {
        await page.waitForTimeout(1200)
        const half = await darkness(page)
        assert.ok(half > 0 && half < 1, `it fades slowly, now ${half}`)
        await shoot(page, 'fading', false)
        await page.waitForTimeout(3200)
        assert.equal(await darkness(page), 1)
        await shoot(page, 'black', false)
      }
    }
    assert.equal(await page.getByRole('progressbar').count(), 0)
    assert.doesNotMatch(await page.locator('main').innerText(), /%/)
    const gaps = fake.asked.slice(1).map((time, i) => time - fake.asked[i]).slice(1)
    assert.ok(gaps.every((gap) => gap >= 1400 && gap < 3000), `asks every 1.5 seconds: ${gaps}`)

    fake.reports.push(report())
    fake.run = run(7, 'done')
    await page.getByRole('heading', { name: 'Lesson passed' }).waitFor()
    const shown = Date.now()
    assert.ok(page.url().includes('/run/'))
    await page.getByRole('heading', { name: 'Lesson failed' }).waitFor()
    assert.equal(await page.evaluate(() => scrollY), 0, 'the result is in sight')
    await shoot(page, 'result', false)
    await page.waitForURL(`**/report/${ID}`)
    const time = Date.now() - shown
    assert.ok(time > 700 && time < 2500, `the result stays about a second: ${time}`)
    const asked = fake.asked.length
    await page.waitForTimeout(2000)
    assert.equal(fake.asked.length, asked, 'it stops asking')
  })

  test('after the fix it still fails: both halves are red', {}, async ({ page, fake }) => {
    fake.reports.push(report({ status_after: 'fail' }, { after: 57 }))
    fake.run = run(7, 'done')
    await page.goto(`${SITE}/run/${ID}`)
    const halves = page.locator('.band section')
    await halves.nth(1).waitFor()
    assert.equal(await page.getByRole('heading', { name: 'Lesson failed' }).count(), 2)
    const colours = await halves.evaluateAll((all) => all.map((half) => getComputedStyle(half).backgroundColor))
    assert.deepEqual(colours, ['rgb(201, 29, 43)', 'rgb(201, 29, 43)'])
    await shoot(page, 'result-after-failed', false)
    await page.waitForURL(`**/report/${ID}`)
  })

  test('a failed run: says why, stops asking, try again keeps the form, ready example', {}, async (visitor) => {
    const { page, fake } = visitor
    await upload(visitor)
    const error = 'This page was not scored: only 2 questions were left. Choose another page.'
    fake.run = run(2, 'failed', { error })
    await page.getByRole('alert').getByText(error, { exact: true }).waitFor()
    assert.equal(await page.getByText('Not started').count(), 4)
    assert.equal(await page.getByText('Waiting', { exact: true }).count(), 0)
    await shoot(page, 'failed')
    const asked = fake.asked.length
    await page.waitForTimeout(2000)
    assert.equal(fake.asked.length, asked)
    assert.equal(await page.getByRole('link', { name: 'Open a ready example' }).getAttribute('href'), '/report/sample-hare-tortoise')
    await page.getByRole('link', { name: 'Try again' }).click()
    assert.equal(await page.getByLabel('Lesson title').inputValue(), 'Hare and tortoise')
    assert.equal(await page.locator('#file-name').innerText(), 'sample-page.png')
    assert.ok(await page.getByRole('radio', { name: /Telugu/ }).isChecked())
    fake.run = run(0)
    await page.getByRole('checkbox').check()
    await page.getByRole('button', { name: 'Test this page' }).click()
    await page.locator('[data-step=read_page][data-state=running]').waitFor()
  })

  test('refresh in the middle: the run and the picture carry on', {}, async (visitor) => {
    const { page, fake } = visitor
    await upload(visitor)
    fake.run = run(3)
    await page.locator('[data-step=listen_before][data-state=running]').waitFor()
    await page.reload()
    await page.locator('[data-step=listen_before][data-state=running]').waitFor()
    await page.getByText(DETAILS[2], { exact: true }).waitFor()
    const picture = page.getByRole('img', { name: 'Your page: Hare and tortoise' })
    assert.ok(await picture.evaluate((img) => img.decode().then(() => img.naturalWidth > 500)))
    fake.run = run(5)
    await page.getByText(DETAILS[4], { exact: true }).waitFor()
    assert.equal(fake.uploads.length, 1, 'the page is not uploaded again')
    await page.evaluate(() => sessionStorage.removeItem('heardright-picture'))
    await page.reload()
    await page.getByText('sample-page.png').waitFor()
  })

  test('PDF: file name and page number instead of a picture, also after a refresh', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.run = run(0)
    await page.goto(`${SITE}/app`)
    await fillForm(page, { file: { name: 'class-9-science.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') } })
    await page.getByLabel('Page number').fill('83')
    await page.getByRole('button', { name: 'Test this page' }).click()
    for (const again of [false, true]) {
      if (again) await page.reload()
      await page.getByText('class-9-science.pdf').waitFor()
      await page.getByText('Page 83', { exact: true }).waitFor()
    }
    assert.ok(fake.uploads[0].includes('name="page"\r\n\r\n83\r\n'))
    await shoot(page, 'pdf')
  })

  test('server out of reach: it says so and keeps asking. Unknown run: it stops', {}, async ({ page, fake }) => {
    fake.run = run(1)
    await page.goto(`${SITE}/run/${ID}`)
    await page.getByText(DETAILS[0], { exact: true }).waitFor()
    fake.runProblem = 'offline'
    await page.getByText('We keep asking').waitFor()
    fake.runProblem = null
    fake.run = run(2)
    await page.getByText(DETAILS[1], { exact: true }).waitFor()
    assert.equal(await page.getByText('We keep asking').count(), 0)
    fake.runProblem = `There is no run called ${ID}.`
    await page.getByRole('alert').getByText(fake.runProblem).waitFor()
  })

  test('keyboard only, and reduced motion goes black at once', { reducedMotion: 'reduce' }, async ({ page, fake }) => {
    fake.run = run(3)
    await page.goto(`${SITE}/app`)
    await page.locator('#ready li a').waitFor()
    await page.locator('#ready li a').focus()
    await page.keyboard.press('Tab')
    assert.equal(await page.evaluate(() => document.activeElement.id), 'file')
    const ring = await page.locator('#file-button').evaluate((label) => getComputedStyle(label.parentElement).outlineStyle)
    assert.equal(ring, 'solid', 'the file button shows where the keyboard is')
    const chooser = page.waitForEvent('filechooser')
    await page.keyboard.press('Space')
    await (await chooser).setFiles({ name: 'page.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') })
    await page.getByLabel('Page number').waitFor()
    await page.keyboard.press('Tab')
    await page.keyboard.type('12')
    await page.keyboard.press('Tab')
    await page.keyboard.type('Plants')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Space')
    await page.keyboard.press('ArrowDown')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Space')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Space')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Enter')
    await page.waitForURL(`**/run/${ID}`)
    assert.ok(fake.uploads[0].includes('name="language"\r\n\r\nhi\r\n'))
    await page.locator('.page-dark[data-dark=true]').waitFor()
    assert.equal(await darkness(page), 1)
    assert.equal(await page.evaluate(() => document.activeElement.id), 'main')
  })

  for (const [width, height] of [[1440, 900], [1024, 768], [390, 844]]) {
    test(`${width} wide: nothing runs off the side`, { width, height }, async (visitor) => {
      const { page, fake } = visitor
      await page.goto(`${SITE}/app`)
      await page.getByText('Credit:').waitFor()
      await noSidewaysScroll(page)
      await shoot(page, `app-${width}`)
      await upload(visitor, { title: 'Averylongtitlewithoutspaces'.repeat(6) })
      fake.run = run(3)
      await page.locator('[data-step=listen_before][data-state=running]').waitFor()
      await noSidewaysScroll(page)
      fake.run = run(4)
      await page.locator('[data-step=describe][data-state=running]').waitFor()
      await page.waitForTimeout(800)
      await shoot(page, `run-${width}`)
      fake.run = run(4, 'failed', { error: 'Something went wrong on our side. Please upload the page again.' })
      await page.getByRole('alert').waitFor()
      await noSidewaysScroll(page)
      await page.getByRole('link', { name: 'Try again' }).click()
      await page.waitForFunction(() => document.activeElement?.id === 'own')
      if (width === 390) {
        await page.getByText('Credit:').waitFor()
        await page.waitForTimeout(1000)
        const top = await page.locator('#own').evaluate((box) => box.getBoundingClientRect().top)
        assert.ok(top > -50 && top < height / 2, `the form is in sight, its top is at ${top}`)
      }
    })
  }
})
