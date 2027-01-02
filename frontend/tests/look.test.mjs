// The look of /report: worlds, slabs, the sheet, the exam rows and the calm version. With a FAKE server.
// The dev server must be running on port 5173. Then: npm test
import assert from 'node:assert/strict'
import { after, before, describe, it } from 'node:test'
import { openBrowser, report, shoot, SITE, visit } from './fake.mjs'

const ID = 'clix-test'
const real = report({ id: ID })
const KEPT = real.exam.filter((question) => question.kept)
const CHANGED = KEPT.filter((question) => question.before.passed !== question.after.passed)
const RED = 'rgb(201, 29, 43)'
const GREEN = 'rgb(0, 117, 74)'
let browser
before(async () => void (browser = await openBrowser()))
after(() => browser.close())

function test(name, options, work) {
  it(name, async () => {
    const visitor = await visit(browser, options)
    visitor.fake.reports = [options.report ?? real]
    visitor.fake.lesson = 'x'
    try {
      await work(visitor)
      assert.deepEqual(visitor.fake.unknown, [], 'calls the fake does not know')
      assert.deepEqual(visitor.fake.errors, [], 'errors in the page')
    } finally {
      await visitor.context.close()
    }
  })
}

const open = async (page) => {
  await page.goto(`${SITE}/report/${ID}`)
  await page.locator('.slab').first().waitFor()
}
const tab = (page, name) => page.getByRole('tab', { name }).click()
const show = (page, name) => page.getByRole('button', { name, exact: true }).click()
const world = (page, name) => page.locator(`.world i.on[data-background=${name}]`).waitFor({ state: 'attached' })
const colours = (page) => page.locator('.band section').evaluateAll((all) => all.map((slab) => getComputedStyle(slab).backgroundColor))
const moving = (page) => page.evaluate(() => document.getAnimations().length)

/** The same page with this many figures. Each one is described after the fix. */
function withFigures(count) {
  const figure = real.blocks.find((block) => block.type === 'figure')
  const word = heardWord()
  const more = Array.from({ length: count - 1 }, (_, i) => ({ ...figure, id: `x${i}`, order: 90 + i, box: [0.6, 0.6 + i * 0.2, 0.9, 0.75 + i * 0.2] }))
  const fixes = more.map(({ id }, i) => ({ ...real.fixes[0], block_id: id, description: { text: `చిత్రం వివరణ ${i}`, en: '' } }))
  const add = (heard, lines) => ({ ...heard, content: { text: [heard.content.text, ...lines].join('\n'), en: '' } })
  return {
    ...real,
    blocks: [...real.blocks, ...more],
    fixes: [...real.fixes, ...fixes],
    heard_before: add(real.heard_before, more.map(() => word)),
    heard_after: add(real.heard_after, fixes.map((fix) => fix.description.text)),
  }
}
function heardWord() {
  let words = real.heard_before.content.text
  for (const block of real.blocks) if (block.type !== 'figure') words = words.replace(block.content.text, '')
  return words.trim()
}

describe('The look of the report', { concurrency: 4 }, () => {
  test('the world follows what is happening, and the needed background loads first', {}, async ({ page }) => {
    const asked = []
    page.on('request', (request) => request.url().includes('.webp') && asked.push(request.url().match(/(\w+)\.webp/)[1]))
    await open(page)
    await world(page, 'dark')
    assert.equal(asked[0], 'dark')
    await tab(page, 'The exam')
    await world(page, 'exam')
    await show(page, 'After')
    await world(page, 'field')
    await tab(page, 'The fix')
    await world(page, 'night')
    await tab(page, 'What she hears')
    await world(page, 'field')
    await page.goto(`${SITE}/`)
    assert.equal(await page.locator('.world').count(), 0)
  })

  test('after also failed: both slabs are red, and never a field', { report: { ...real, status_after: 'fail', scores: { ...real.scores, after: 57 } } }, async ({ page }) => {
    await open(page)
    assert.deepEqual(await colours(page), [RED, RED])
    await show(page, 'After')
    await world(page, 'dark')
    await tab(page, 'The exam')
    await world(page, 'exam')
  })

  const unmeasured = {
    ...real,
    status_after: null,
    heard_after: null,
    scores: { ...real.scores, after: null },
    exam: real.exam.map((question) => ({ ...question, after: null })),
  }
  test('after is not measured: it says so, no number, and the hole stays', { report: unmeasured }, async ({ page }) => {
    await open(page)
    const second = page.locator('.band section').nth(1)
    await second.getByRole('heading', { name: 'Not measured yet' }).waitFor()
    assert.doesNotMatch(await second.innerText(), /\d/)
    await show(page, 'After')
    await world(page, 'dark')
    assert.equal(await page.locator('.hole').count(), 1)
    await tab(page, 'The exam')
    await page.locator('.row .chip[data-now=true]').first().getByText('Not measured yet').waitFor()
  })

  test('scores: red and green, they roll once, and screen readers only get the real ones', {}, async ({ page }) => {
    await open(page)
    assert.deepEqual(await colours(page), [RED, GREEN])
    const scores = page.locator('.slab-score')
    for (const [i, score] of [real.scores.before, real.scores.after].entries()) {
      assert.equal(await scores.nth(i).locator('.sr-only').innerText(), `${score} out of 100`)
      await scores.nth(i).locator('[aria-hidden]', { hasText: new RegExp(`^${score}$`) }).waitFor()
    }
    await show(page, 'After')
    assert.equal(await scores.nth(1).locator('[aria-hidden]').innerText(), String(real.scores.after))
  })

  test('rows: closed at first, they open with Enter, and only changed rows flip', {}, async ({ page }) => {
    await open(page)
    await tab(page, 'The exam')
    const rows = page.locator('.row')
    assert.equal(await rows.count(), KEPT.length)
    assert.equal(await page.locator('.more').count(), 0)
    assert.equal(await page.locator('[class*=flip-]').count(), 0, 'nothing flips when the tab opens')
    const first = rows.first().getByRole('button')
    await first.focus()
    await page.keyboard.press('Enter')
    assert.equal(await first.getAttribute('aria-expanded'), 'true')
    await rows.first().getByText('Right answer', { exact: true }).waitFor()
    await rows.first().getByText("Listener's pick after").waitFor()
    await show(page, 'After')
    const flipped = await page.locator('.flip-after').evaluateAll((all) => all.map((row) => [row.dataset.row, getComputedStyle(row.querySelector('button')).animationDelay]))
    assert.deepEqual(flipped, CHANGED.map(({ id }, i) => [id, i ? `${i * 0.04}s` : '0s']))
    assert.equal(await first.getAttribute('aria-expanded'), 'true', 'an open row stays open')

    const dropped = page.locator('details.dropped')
    assert.equal(await dropped.getAttribute('open'), null)
    assert.equal(await dropped.getByText(/^Dropped: /).first().isVisible(), false)
    await dropped.locator('summary').click()
    assert.equal(await dropped.getByText(/^Dropped: /).count(), real.exam.length - KEPT.length)
  })

  for (const count of [1, 2, 3])
    test(`${count} on the page: a hole for each figure, then its description`, { report: withFigures(count) }, async ({ page }) => {
      await open(page)
      assert.equal(await page.locator('.under .hole').count(), count)
      assert.deepEqual(await page.locator('.under .hole').allInnerTexts(), Array(count).fill(heardWord()))
      assert.equal(await page.locator('.void').count(), count)
      const slider = page.getByRole('slider', { name: 'Peel the page to see what she gets' })
      await slider.focus()
      await page.keyboard.press('End')
      assert.equal(await page.locator('.top').evaluate((top) => getComputedStyle(top).clipPath), 'inset(0px 0px 0px 100%)')
      await shoot(page, `holes-${count}`, false)
      await show(page, 'After')
      assert.equal(await page.locator('.under .hole').count(), 0)
      assert.equal(await page.locator('.under .told').count(), count)
      await page.locator('.figure-box').last().click()
      assert.equal(await page.getByRole('tab', { name: 'The exam' }).getAttribute('aria-selected'), 'true')
      await page.getByText('Only questions about the chosen figure').waitFor()
    })

  test('calm version: nothing moves, nothing is missing, and it is remembered', {}, async ({ page }) => {
    await open(page)
    const calm = page.getByRole('button', { name: 'Calm version, no motion' })
    await calm.click()
    assert.equal(await calm.getAttribute('aria-pressed'), 'true')
    for (const again of [false, true]) {
      if (again) await page.reload()
      await page.locator('.slab').first().waitFor()
      assert.equal(await page.locator('.slab-score [aria-hidden]').nth(1).innerText(), String(real.scores.after))
      await page.mouse.move(100, 100)
      await page.mouse.move(900, 700)
      assert.equal(await page.locator('.sheet').evaluate((sheet) => Number(sheet.style.getPropertyValue('--mx'))), 0)
      await show(page, 'After')
      await tab(page, 'The exam')
      assert.equal(await moving(page), 0)
      assert.equal(await page.locator('.row').count(), KEPT.length)
    }
    await calm.click()
    assert.equal(await page.evaluate(() => localStorage.length), 0)
    await page.goto(`${SITE}/app`)
    await calm.waitFor()
  })

  test('reduced motion: nothing moves, and the scores are there at once', { reducedMotion: 'reduce' }, async ({ page }) => {
    await open(page)
    assert.equal(await page.locator('.slab-score [aria-hidden]').nth(1).innerText(), String(real.scores.after))
    await show(page, 'After')
    await tab(page, 'The exam')
    assert.equal(await moving(page), 0)
  })

  test('storage is blocked: the page and the calm button still work', {}, async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(window, 'localStorage', { get: () => { throw new Error('blocked') } }))
    await open(page)
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    assert.equal(await moving(page), 0)
  })

  test('the sample banner, and a page picture that does not load', { report: { ...real, is_sample: true, page_image_url: '/mock/missing.png' } }, async ({ page }) => {
    await open(page)
    await page.getByText('Sample data. Not a real result.').waitFor()
    await page.getByText("The picture of this page didn't load.").waitFor()
    await page.locator('.figure-box').first().click()
    await page.getByText('Only questions about the chosen figure').waitFor()
  })

  for (const [width, height] of [[1440, 900], [1024, 768], [390, 844]])
    test(`${width} wide: nothing runs off the side, and Before and After never cover the tabs`, { width, height, report: withFigures(3) }, async ({ page }) => {
      await open(page)
      for (const choice of ['Before', 'After'])
        for (const name of ['What she hears', 'The exam', 'The fix']) {
          await show(page, choice)
          await tab(page, name)
          const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
          assert.ok(content <= screen, `${name}: page is ${content} wide on a ${screen} screen`)
        }
      if (width >= 900) {
        await page.evaluate(() => window.scrollTo({ top: document.querySelector('.desk').getBoundingClientRect().top + scrollY - 70, behavior: 'instant' }))
        const [bar, tabs] = await page.evaluate(() => ['.switch .pill', '.tabs'].map((name) => document.querySelector(name).getBoundingClientRect().toJSON()))
        assert.ok(bar.bottom <= tabs.top, `the switch ends at ${bar.bottom}, the tabs start at ${tabs.top}`)
      }
    })
})
