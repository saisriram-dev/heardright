// "The fix" tab with a FAKE server. It tests the screen, not the Listener: every answer below is written by hand.
// The dev server must be running on port 5173. Then: npm test
import assert from 'node:assert/strict'
import { after, before, describe, it } from 'node:test'
import { openBrowser, report, shoot, SITE, visit } from './fake.mjs'

const CACHE_ONLY = 'Only saved AI answers are switched on right now, so a new description cannot be tested. Nothing was changed.'
const ID = 'clix-test'
const real = report({ id: ID })
const SAVED = real.fixes[0].description.text
const QUESTIONS = real.exam.filter((question) => question.kept && question.about === 'b2')
let browser
before(async () => void (browser = await openBrowser()))
after(() => browser.close())

/** The backend's answer. right = what the Listener now gets right. */
function answer({ right, broken = [], repaired = [], score = 50 }) {
  const attempts = QUESTIONS.map(({ id, answer }) => [id, { choices: right.includes(id) ? [answer, answer, answer] : [4, 4, 4], passed: right.includes(id) }])
  return { body: { score, broken, repaired, attempts: Object.fromEntries(attempts) } }
}
const SAME = ['q2', 'q3', 'q4', 'q5', 'q6'] // q7 is wrong with the saved words too
const later = (reply, ms = 400) => () => new Promise((done) => setTimeout(done, ms, reply))

function test(name, options, work) {
  it(name, async () => {
    const visitor = await visit(browser, options)
    visitor.fake.reports = [real]
    visitor.fake.lesson = 'x'.repeat(184_000)
    try {
      await work(visitor)
      assert.deepEqual(visitor.fake.unknown, [], 'calls the fake does not know')
      assert.deepEqual(visitor.fake.errors, [], 'errors in the page')
    } finally {
      await visitor.context.close()
    }
  })
}

async function open({ page }) {
  await page.goto(`${SITE}/report/${ID}`)
  await page.getByRole('tab', { name: 'The fix' }).click()
  await box(page).waitFor()
}
const box = (page) => page.getByRole('textbox', { name: /What she hears/ })
const button = (page, name) => page.getByRole('button', { name, exact: true })
const card = (page, id) => page.locator(`[data-question=${id}]`)
const result = (page) => page.locator('[data-result]')
const turned = (page) => page.locator('.turn-card[data-turned=true]').count()
const noSidewaysScroll = async (page) => {
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
  assert.ok(content <= screen, `page is ${content} wide on a ${screen} screen`)
}

describe('The fix tab with a fake server', { concurrency: 4 }, () => {
  test('a planted mistake is caught, and the page goes back to normal', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.retest = later(answer({ right: ['q4', 'q5', 'q6'], broken: ['q2', 'q3'], score: 57 }))
    await open(visitor)
    await shoot(page, 'fix-1-normal')
    await button(page, 'Plant a mistake').dblclick()
    const waiting = button(page, 'Listening...')
    await waiting.waitFor()
    assert.equal(await waiting.getAttribute('aria-disabled'), 'true')
    await waiting.click({ force: true })
    await button(page, 'Test my version').click({ force: true })
    await result(page).getByText('2 questions broke', { exact: true }).waitFor()
    assert.equal(fake.retests.length, 1, 'it cannot be pressed twice')
    const [sent] = fake.retests
    assert.deepEqual([sent.id, sent.block_id, sent.keep, sent.key], [ID, 'b2', false, undefined])
    assert.notEqual(sent.description, SAVED)
    assert.equal(await box(page).inputValue(), sent.description)

    const says = await page.locator('#change-b2').innerText()
    const [, old, now] = says.match(/^We changed one number: (\S+) is now (\S+)\.$/)
    assert.notEqual(old, now)
    assert.deepEqual(await page.locator('.words-box mark').allInnerTexts(), [now])
    for (const [id, words] of [['q2', 'Broke'], ['q3', 'Broke'], ['q4', 'Still right'], ['q7', 'Still wrong']]) {
      await card(page, id).getByText(words, { exact: true }).waitFor()
      const colour = await card(page, id).locator('.turn-card-back').evaluate((side) => getComputedStyle(side).backgroundColor)
      assert.equal(colour, words === 'Still right' ? 'rgb(0, 117, 74)' : 'rgb(201, 29, 43)')
    }
    await result(page).getByText('1 question still wrong, as with the saved words.').waitFor()
    await result(page).getByText('Lesson score with these words: 57').waitFor()
    assert.equal(await result(page).getAttribute('role'), 'status', 'screen readers hear the result')
    assert.equal(await button(page, 'Save and approve').count(), 0, 'a planted mistake cannot be saved')
    await page.waitForTimeout(1100)
    await shoot(page, 'fix-2-caught')

    await button(page, 'Put it back').click()
    await page.getByText('The saved words are back.').waitFor()
    assert.equal(await box(page).inputValue(), SAVED)
    assert.equal(await page.locator('.words-box mark').count(), 0)
    assert.equal(await turned(page), 0)
    assert.equal((await result(page).innerText()).trim(), '')
    await button(page, 'Approve').waitFor()
    await page.waitForTimeout(1100)
    await shoot(page, 'fix-3-back')
  })

  test('a planted mistake that is not caught: it says so. The next press plants another one', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.retest = () => answer({ right: SAME, score: 86 })
    await open(visitor)
    const seen = new Set([SAVED])
    for (let i = 1; i <= 3; i++) {
      await button(page, 'Plant a mistake').click()
      await result(page).getByText('Nothing broke. Our exam missed this one.').waitFor()
      await button(page, 'Plant a mistake').waitFor()
      seen.add(await box(page).inputValue())
      assert.equal(fake.retests.length, i)
    }
    assert.equal(seen.size, 4, 'three different mistakes')
    assert.match(await page.locator('#change-b2').innerText(), /changed one number|swapped two letters/)
    assert.equal(await turned(page), 6)
    await shoot(page, 'fix-missed')
  })

  test('my own words: repaired, still wrong, and nothing broke without blaming the exam', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.retest = () => answer({ right: [...SAME, 'q7'], repaired: ['q7'], score: 100 })
    await open(visitor)
    const mine = `${SAVED} Mine.`
    await box(page).fill(mine)
    await button(page, 'Test my version').click()
    await result(page).getByText('Nothing broke', { exact: true }).waitFor()
    await result(page).getByText('1 question repaired').waitFor()
    await card(page, 'q7').getByText('Repaired', { exact: true }).waitFor()
    assert.equal(await result(page).getByText('missed').count(), 0)
    assert.equal(fake.retests[0].description, mine)
    await shoot(page, 'fix-repaired')
    await box(page).fill(`${mine} More.`)
    await result(page).getByText('You changed the words after this test.').waitFor()

    fake.retest = () => answer({ right: SAME, score: 86 })
    await button(page, 'Test my version').click()
    await result(page).getByText('1 question still wrong').waitFor()
    assert.equal(await page.getByText('Broke', { exact: true }).count(), 0, 'wrong before and wrong now is not broken')
  })

  for (const [status, error] of [
    [503, CACHE_ONLY],
    [400, 'The description is empty. Please write a few words.'],
    [429, 'You have tried 20 descriptions in the last hour, which is the limit. Please try again later.'],
  ])
    test(`${status}: the backend sentence, the typed words stay, no result`, {}, async (visitor) => {
      const { page, fake } = visitor
      fake.retest = () => ({ status, body: { error } })
      await open(visitor)
      await box(page).fill('My words')
      await button(page, 'Test my version').click()
      await page.getByRole('alert').getByText(error, { exact: true }).waitFor()
      assert.equal(await turned(page), 0)
      assert.equal((await result(page).innerText()).trim(), '')
      // Another tab and back: still there.
      await page.getByRole('tab', { name: 'The exam' }).click()
      await page.getByRole('tab', { name: 'The fix' }).click()
      assert.equal(await box(page).inputValue(), 'My words')
      await shoot(page, `fix-${status}`)
    })

  test('503 after planting: no caught mistake is made up', {}, async (visitor) => {
    const { page, fake } = visitor
    fake.retest = () => ({ status: 503, body: { error: CACHE_ONLY } })
    await open(visitor)
    await button(page, 'Plant a mistake').click()
    await page.getByRole('alert').getByText(CACHE_ONLY).waitFor()
    await page.locator('#change-b2').getByText('is now').waitFor()
    assert.equal(await turned(page), 0)
    assert.equal(await page.getByText(/broke|missed this one/).count(), 0)
  })

  test('save and approve: 403 first, then saved, approved and loaded again', {}, async (visitor) => {
    const { page, fake } = visitor
    const wrongKey = 'The admin key is wrong. Please check it and try again.'
    const fix = { ...real.fixes[0], description: { text: 'Better words', en: '' }, words: 2 }
    fake.retest = ({ key }) => {
      if (key !== 'right') return { status: 403, body: { error: wrongKey } }
      fake.reports = [{ ...real, fixes: [{ ...fix, state: 'edited' }] }]
      return answer({ right: SAME, score: 86 })
    }
    fake.approve = () => {
      fake.reports = [{ ...real, fixes: [{ ...fix, state: 'approved' }] }]
      return { body: fake.reports[0] }
    }
    await open(visitor)
    await box(page).fill('Better words')
    await page.getByLabel("Teacher's admin key").fill('wrong')
    await button(page, 'Save and approve').click()
    await page.getByRole('alert').getByText(wrongKey, { exact: true }).waitFor()
    assert.equal(await box(page).inputValue(), 'Better words')
    assert.equal(fake.approvals.length, 0)
    await page.getByLabel("Teacher's admin key").fill('right')
    await page.keyboard.press('Enter')
    await page.getByText('Approved', { exact: true }).waitFor()
    await page.getByText('Saved version: 2 words').waitFor()
    assert.equal(await box(page).inputValue(), 'Better words')
    assert.deepEqual([fake.retests[1].keep, fake.retests[1].key, fake.approvals[0].key], [true, 'right', 'right'])
    await page.waitForFunction(() => document.activeElement?.textContent === 'Approved')
    const kept = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie]))
    assert.ok(!kept.includes('right'), 'the key is only in memory')
  })

  test('real listeners, file size, and words where nothing can be planted', {}, async (visitor) => {
    const { page, fake } = visitor
    await open(visitor)
    const panel = page.locator('[data-listeners]')
    await panel.getByText('Not measured yet', { exact: true }).waitFor()
    await page.locator('[data-size]').getByText('184 KB', { exact: true }).waitFor()
    assert.match(await page.getByRole('link', { name: /Download the fixed lesson/ }).getAttribute('href'), /\/api\/reports\/clix-test\/lesson\.html$/)
    await box(page).fill('No numbers here')
    await button(page, 'Plant a mistake').click()
    await page.getByText("We can't plant a mistake here.").waitFor()
    assert.equal(fake.retests.length, 0)

    fake.listening = { before: { people: 4, correct: 6, total: 24, score: 25 }, after: { people: 5, correct: 24, total: 30, score: 80 }, note: 'Sighted people are a stand-in.' }
    fake.lesson = null
    await page.reload()
    await page.getByRole('tab', { name: 'The fix' }).click()
    await panel.getByText('4 people. 6 of 24 answers right.').waitFor()
    await panel.getByText('5 people. 24 of 30 answers right.').waitFor()
    await panel.getByText('Sighted people are a stand-in.').waitFor()
    await page.waitForLoadState('networkidle')
    assert.equal(await page.locator('[data-size]').count(), 0, 'no size when it is not measured')
    await shoot(page, 'fix-listeners')
  })

  test('two figures: each has its own box and questions. One without questions says so', {}, async (visitor) => {
    const { page, fake } = visitor
    const second = { ...real.blocks[1], id: 'b3', order: 3 }
    fake.reports = [{ ...real, blocks: [...real.blocks, second], fixes: [...real.fixes, { ...real.fixes[0], block_id: 'b3', description: { text: '5 boxes', en: '' } }] }]
    fake.retest = () => ({ body: { score: 86, broken: [], repaired: [], attempts: {} } })
    await page.goto(`${SITE}/report/${ID}`)
    await page.getByRole('tab', { name: 'The fix' }).click()
    const figure = page.locator('[data-fix=b3]')
    await figure.getByText('The exam has no question about this figure.').waitFor()
    await button(figure, 'Plant a mistake').click()
    await figure.getByText("The exam has no question about this figure, so it can't notice a mistake here.").waitFor()
    assert.equal(fake.retests[0].block_id, 'b3')
    assert.equal(await box(page.locator('[data-fix=b2]')).inputValue(), SAVED)
  })

  test('keyboard only, and reduced motion turns no cards', { reducedMotion: 'reduce' }, async (visitor) => {
    const { page, fake } = visitor
    fake.retest = later(answer({ right: ['q3', 'q4', 'q5', 'q6'], broken: ['q2'], score: 71 }), 200)
    await page.goto(`${SITE}/report/${ID}`)
    await page.getByRole('tab', { name: 'What she hears' }).focus()
    await page.keyboard.press('End')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Tab')
    const here = () => page.evaluate(() => document.activeElement.textContent || document.activeElement.id)
    assert.equal(await page.evaluate(() => document.activeElement.id), 'words-b2')
    await page.keyboard.press('Tab')
    assert.equal(await here(), 'Test my version')
    await page.keyboard.press('Tab')
    await page.keyboard.press('Enter')
    await page.keyboard.press('Enter')
    await result(page).getByText('1 question broke', { exact: true }).waitFor()
    assert.equal(fake.retests.length, 1)
    assert.equal(await here(), 'Plant a mistake', 'the keyboard stays where it was')
    const inner = card(page, 'q2').locator('> div')
    assert.match(await inner.evaluate((box) => getComputedStyle(box).transitionDuration + getComputedStyle(box).transitionProperty), /^0s|none/)
    await page.keyboard.press('Tab')
    await page.keyboard.press('Space')
    assert.equal(await box(page).inputValue(), SAVED)
    assert.equal(await here(), 'Put it back')
  })

  for (const [width, height] of [[1440, 900], [1024, 768], [390, 844]])
    test(`${width} wide: nothing runs off the side, and the marked words lie under the typed ones`, { width, height }, async (visitor) => {
      const { page, fake } = visitor
      fake.retest = () => answer({ right: ['q4', 'q5', 'q6'], broken: ['q2', 'q3'], score: 57 })
      await open(visitor)
      await noSidewaysScroll(page)
      await button(page, 'Plant a mistake').click()
      await result(page).getByText('2 questions broke').waitFor()
      await noSidewaysScroll(page)
      const [words, room] = await box(page).evaluate((area) => [area.scrollHeight, area.clientHeight])
      assert.ok(words <= room + 1, `the box shows all its words: ${words} in ${room}`)
      await page.waitForTimeout(1100)
      const sides = await page.locator('.turn-card-back').evaluateAll((all) => all.map((side) => side.scrollWidth <= side.clientWidth + 1))
      assert.ok(sides.every(Boolean), 'no words run out of a card')
      await shoot(page, `fix-${width}`)
    })
})
