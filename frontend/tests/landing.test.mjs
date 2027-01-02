// The landing page: words, chapters, keyboard, calm version and clean-up. With a FAKE server.
// The dev server must be running on port 5173. Then: npm test
// One at a time: several 3D worlds at once on one computer would be too slow.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, describe, it } from 'node:test'
import { openBrowser, report, SITE, visit } from './fake.mjs'

const NAMES = ['Book', 'Page', 'Silence', 'Exam', 'Race', 'Night']
const WORDS = [
  ['Who tests the lesson?', 'We test students all the time. HeardRight tests the page first.'],
  ['One real page.', 'Words, and one graph. Almost the whole lesson is in the graph.'],
  ['చిత్రం', 'Image. In every language, one word is all she hears.', 'Tested in Telugu and Hindi so far.'],
  ['What distance does point B show on the graph?', 'A real question from the exam. Without the graph, nobody can know.'],
  ['Now she hears the race.', 'The hare rests at 60 metres for 7 minutes. The tortoise never stops.'],
  ['Test the lesson, not the student.', 'Test a page'],
]
const PICTURE = [['te', 'చిత్రం'], ['hi', 'चित्र'], ['ta', 'படம்'], ['kn', 'ಚಿತ್ರ'], ['ml', 'ചിത്രം'], ['bn', 'ছবি'], ['gu', 'ચિત્ર'], ['pa', 'ਤਸਵੀਰ'], ['or', 'ଚିତ୍ର']]
const HEAVY = /three|world|lenis|photos|\.hdr|page_8/
const CREDIT = 'Book pages: CLIx, © TISS, CC BY 4.0. Skies: Poly Haven, CC0.'
let browser
before(async () => void (browser = await openBrowser()))
after(() => browser.close())

function test(name, options, work) {
  it(name, async () => {
    const visitor = await visit(browser, options)
    visitor.heavy = []
    visitor.page.on('request', (request) => {
      const { pathname, search } = new URL(request.url())
      // src/world.ts is the small file for the still backgrounds of /report.
      // The dev server answers "?import" with one line that only holds the address of a photo, not with the photo.
      if (HEAVY.test(pathname) && search !== '?import' && !/\/src\/(world\.ts|three\/(open|can3d)\.ts)$/.test(pathname)) visitor.heavy.push(pathname)
    })
    try {
      await work(visitor)
      assert.deepEqual(visitor.fake.unknown, [], 'calls the fake does not know')
      assert.deepEqual(visitor.fake.errors, [], 'errors in the page')
    } finally {
      await visitor.context.close()
    }
  })
}

const isOpen = (page) => page.locator('.landing-cover[data-open=true]').waitFor({ state: 'attached' })
const isCalm = (page) => page.locator('.landing-calm').waitFor()
const place = (page) => page.evaluate(() => scrollY / (document.querySelector('.landing-track').offsetHeight - innerHeight))
const chapter = (page, name) => page.getByRole('navigation', { name: 'Chapters' }).getByRole('link', { name })
const isShown = (page, i) => page.waitForFunction((i) => document.querySelectorAll('.landing section')[i].classList.contains('on'), i)

async function everyWordOnce(page) {
  const tree = await page.locator('main').ariaSnapshot()
  let from = 0
  for (const words of WORDS.flat()) {
    assert.equal(tree.split(words).length, 2, `"${words}" is there once, as a whole`)
    assert.ok(tree.indexOf(words) > from, `"${words}" is in the right order`)
    from = tree.indexOf(words)
  }
}
async function nothingSideways(page) {
  const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
  assert.ok(content <= screen, `page is ${content} wide on a ${screen} screen`)
}

describe('The landing page', { concurrency: 1 }, () => {
  it('the chapter links go to the places that world.js names', () => {
    const read = (file) => readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8')
    const inWorld = JSON.parse(read('three/world.js').match(/CHAPTERS = (\[[^\]]+\])/)[1].replaceAll(/([[ ])\./g, '$10.'))
    assert.deepEqual([...read('pages/Landing.tsx').matchAll(/ at: ([\d.]+)/g)].map((found) => Number(found[1])), inWorld)
  })

  test('3D: one hidden canvas, every sentence once, chapters, Skip, and the last button', {}, async ({ page }) => {
    await page.goto(`${SITE}/`)
    await page.getByRole('heading', { level: 1, name: 'Who tests the lesson?' }).waitFor()
    await everyWordOnce(page)
    assert.equal(await page.getByRole('heading', { name: 'చిత్రం' }).getAttribute('lang'), 'te')
    await isOpen(page)
    assert.equal(await page.locator('canvas').count(), 1, 'StrictMode leaves one canvas')
    assert.equal(await page.locator('canvas').getAttribute('aria-hidden'), 'true')
    assert.equal(await page.getByRole('navigation', { name: 'Chapters' }).getByRole('link').count(), 6)
    for (const i of [3, 1]) {
      await chapter(page, NAMES[i]).focus()
      await page.keyboard.press('Enter')
      await isShown(page, i)
      assert.equal(await chapter(page, NAMES[i]).getAttribute('aria-current'), 'step')
    }
    await page.waitForFunction(() => document.querySelector('.landing').dataset.theme === 'studio')
    await everyWordOnce(page)
    await page.getByRole('button', { name: 'Skip' }).press('Enter')
    await isShown(page, 5)
    await page.keyboard.press('Tab')
    assert.equal(await page.evaluate(() => document.activeElement.textContent), 'Test a page')
    await page.keyboard.press('Enter')
    await page.waitForURL('**/app')
    await page.getByRole('heading', { level: 1, name: 'Test a page' }).waitFor()
    assert.equal(await page.evaluate(() => scrollY), 0, '/app starts at the top')
    assert.equal(await page.locator('canvas').count(), 0)
  })

  test('Silence: nine words, Telugu first and last, nothing moves, and it starts again', {}, async ({ page }) => {
    await page.goto(`${SITE}/`)
    await isOpen(page)
    // Writes down every change: which word, when, and where the word and the lines below it are.
    await page.evaluate(() => {
      window.seen = []
      const silence = document.getElementById('silence')
      const note = () => {
        const on = [...silence.querySelectorAll('.picture-word [data-on=true]')]
        const places = [silence.querySelector('h2'), ...silence.querySelectorAll('p')].map((one) => [one.offsetLeft, one.offsetTop, one.offsetWidth, one.offsetHeight])
        seen.push({ words: on.map((one) => [one.lang, one.textContent]), at: performance.now(), places: JSON.stringify(places) })
      }
      new MutationObserver(note).observe(silence, { subtree: true, attributeFilter: ['data-on'] })
      new MutationObserver(() => silence.classList.contains('on') && !seen.length && note()).observe(silence, { attributeFilter: ['class'] })
    })
    await chapter(page, 'Silence').press('Enter')
    await page.waitForFunction(() => seen.length === 10)
    await everyWordOnce(page)
    await page.waitForTimeout(1500)
    const seen = await page.evaluate(() => window.seen)
    assert.deepEqual(seen.map(({ words }) => words), [...PICTURE, PICTURE[0]].map((one) => [one]), 'one at a time, in order, and Telugu stays')
    assert.equal(new Set(seen.map(({ places }) => places)).size, 1, 'nothing moved')
    const stays = seen.slice(1).map(({ at }, i) => Math.round(at - seen[i].at))
    assert.ok(stays[0] > 1800 && stays[0] < 2500, `Telugu stays ${stays[0]} ms`)
    assert.ok(stays.slice(1).every((ms) => ms > 400 && ms < 900), `the others stay ${stays.slice(1)} ms`)

    const word = () => page.locator('#silence [data-on=true]').getAttribute('lang')
    await chapter(page, 'Exam').press('Enter')
    await isShown(page, 3)
    await chapter(page, 'Silence').press('Enter')
    await isShown(page, 2)
    assert.equal(await word(), 'te')
    await page.waitForFunction(() => document.querySelector('#silence [data-on=true]').lang === 'kn')
    await chapter(page, 'Exam').press('Enter') // leaves in the middle
    await isShown(page, 3)
    await chapter(page, 'Silence').press('Enter')
    await isShown(page, 2)
    assert.equal(await word(), 'te', 'from Telugu again')
  })

  test('Silence, calm: a list of all nine, and nothing changes', { reducedMotion: 'reduce' }, async ({ page }) => {
    await page.goto(`${SITE}/`)
    await isCalm(page)
    const list = page.locator('#silence').getByRole('listitem')
    const words = () => list.evaluateAll((all) => all.map((one) => [one.lang, one.textContent]))
    assert.deepEqual(await words(), PICTURE)
    const before = await page.locator('#silence').innerHTML()
    await page.waitForTimeout(2800)
    assert.equal(await page.locator('#silence').innerHTML(), before)
  })

  test('Tab reaches the last button from the top, and brings its words along', {}, async ({ page }) => {
    await page.goto(`${SITE}/`)
    for (const name of ['Sound on', 'Calm version, no motion', 'Skip to the end', 'Test a page']) {
      await page.keyboard.press('Tab')
      assert.equal(await page.evaluate(() => document.activeElement.textContent), name)
    }
    await isShown(page, 5)
    assert.ok((await place(page)) > 0.99)
  })

  test('to /app and back five times: never more than one canvas', {}, async ({ page, fake }) => {
    await page.goto(`${SITE}/`)
    for (let i = 0; i < 5; i++) {
      await page.locator('canvas').waitFor()
      assert.equal(await page.locator('canvas').count(), 1)
      await page.getByRole('link', { name: 'Test a page' }).press('Enter')
      await page.getByRole('heading', { level: 1, name: 'Test a page' }).waitFor()
      assert.equal(await page.locator('canvas').count(), 0)
      assert.equal(await page.evaluate(() => document.documentElement.classList.contains('lenis')), false)
      await page.getByRole('link', { name: 'HeardRight', exact: true }).click()
    }
    assert.deepEqual(fake.errors, [])
  })

  test('calm button: same words, no 3D, and the choice is shared with the other pages', {}, async ({ page, heavy }) => {
    await page.goto(`${SITE}/app`)
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    await page.getByRole('link', { name: 'HeardRight', exact: true }).click()
    await isCalm(page)
    await everyWordOnce(page)
    assert.equal(await page.locator('canvas, .landing-track').count(), 0)
    await chapter(page, 'Exam').click()
    await page.waitForFunction(() => Math.abs(document.getElementById('exam').getBoundingClientRect().top) < 150)
    await page.getByText(CREDIT).waitFor()
    await page.reload()
    await isCalm(page)
    assert.deepEqual(heavy, [], 'the calm version downloads no 3D')
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    await page.locator('canvas').waitFor()
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    await isCalm(page)
    assert.equal(await page.locator('canvas').count(), 0)
  })

  const byItself = {
    'reduced motion': [{ reducedMotion: 'reduce' }, () => {}],
    'no WebGL 2': [{}, () => {
      const real = HTMLCanvasElement.prototype.getContext
      HTMLCanvasElement.prototype.getContext = function (kind, ...more) {
        return kind === 'webgl2' ? null : real.call(this, kind, ...more)
      }
    }],
    'a phone with 4 GB': [{ width: 390, height: 844 }, () => {
      Object.defineProperty(navigator, 'deviceMemory', { get: () => 4 })
      Object.defineProperty(screen, 'width', { get: () => 390 })
      const real = window.matchMedia.bind(window)
      window.matchMedia = (query) => (query === '(pointer: coarse)' ? { matches: true } : real(query))
    }],
  }
  for (const [name, [options, prepare]] of Object.entries(byItself))
    test(`calm by itself: ${name}`, options, async ({ page, heavy }) => {
      await page.addInitScript(prepare)
      await page.goto(`${SITE}/`)
      await isCalm(page)
      await everyWordOnce(page)
      assert.equal(await page.locator('canvas').count(), 0)
      assert.deepEqual(heavy, [])
      assert.equal(await page.evaluate(() => localStorage.length), 0, 'the visitor chose nothing, so nothing is saved')
    })

  test('a photo that is missing gives the calm version', {}, async ({ page }) => {
    await page.route('**/page_83.webp', (route) => route.fulfill({ status: 404 }))
    await page.goto(`${SITE}/`)
    await page.locator('.landing-calm').waitFor({ timeout: 5000 })
    await everyWordOnce(page)
    assert.equal(await page.locator('canvas').count(), 0)
  })

  test('a sky that cannot be read gives the calm version at once, not after 25 seconds', {}, async ({ page, fake }) => {
    // The first picture in the file is good. The second one (the brightness) is broken, so only world.js finds out.
    await page.route('**/night_sky.hdr.jpg', async (route) => {
      const answer = await route.fetch()
      const body = await answer.body()
      const size = body.indexOf(Buffer.from([0xff, 0xc0]), body.lastIndexOf(Buffer.from([0xff, 0xd8, 0xff])))
      body.fill(0, size + 5, size + 9) // now it says it is 0 wide and 0 high
      await route.fulfill({ response: answer, body })
    })
    await page.goto(`${SITE}/`)
    await page.locator('.landing-calm').waitFor({ timeout: 12000 })
    assert.equal(await page.locator('canvas').count(), 0)
    assert.ok(fake.errors.length > 0, 'world.js threw')
    fake.errors = []
  })

  test('slow files: real progress, words at once, and the calm version only after 25 seconds', {}, async ({ page }) => {
    await page.clock.install()
    await page.route('**/sunrise_field.hdr.jpg', () => {})
    await page.goto(`${SITE}/`)
    await page.clock.runFor(200)
    await page.getByText('Opening the book: 5 of 6 files are in.').waitFor()
    assert.equal(await page.getByRole('progressbar').evaluate((bar) => bar.value / bar.max), 5 / 6)
    await everyWordOnce(page)
    await page.clock.runFor(23000)
    assert.equal(await page.locator('.landing-calm').count(), 0, 'still waiting after 23 seconds')
    await page.clock.runFor(3000)
    await isCalm(page)
  })

  test('the calm button works while the files are still coming', {}, async ({ page }) => {
    await page.route('**/sunrise_field.hdr.jpg', () => {})
    await page.goto(`${SITE}/`)
    await page.getByText('5 of 6 files').waitFor()
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    await page.locator('.landing-calm').waitFor({ timeout: 1000 })
    assert.equal(await page.getByRole('progressbar').count(), 0)
  })

  test('storage is blocked: the page and the calm button still work', {}, async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(window, 'localStorage', { get: () => { throw new Error('blocked') } }))
    await page.goto(`${SITE}/`)
    await page.getByRole('button', { name: 'Calm version, no motion' }).click()
    await isCalm(page)
  })

  // ---------- Sound, results, and the way to /app ----------

  /** 3 seconds of a loud tone */
  function tone() {
    const count = 24000
    const file = Buffer.alloc(44 + count * 2)
    file.write('RIFF', 0); file.writeUInt32LE(36 + count * 2, 4); file.write('WAVEfmt ', 8); file.writeUInt32LE(16, 16)
    file.writeUInt16LE(1, 20); file.writeUInt16LE(1, 22); file.writeUInt32LE(8000, 24); file.writeUInt32LE(16000, 28)
    file.writeUInt16LE(2, 32); file.writeUInt16LE(16, 34); file.write('data', 36); file.writeUInt32LE(count * 2, 40)
    for (let i = 0; i < count; i++) file.writeInt16LE(Math.round(20000 * Math.sin(i / 3)), 44 + i * 2)
    return file
  }
  const lesson = (before, after) => {
    const one = report({ id: 'clix-hare-tortoise' })
    return { ...one, heard_before: { ...one.heard_before, audio_url: before }, heard_after: { ...one.heard_after, audio_url: after } }
  }
  /** Notes every sound that starts and stops. */
  const listenIn = (page) => page.addInitScript(() => {
    window.sounds = []
    const { start, stop } = AudioBufferSourceNode.prototype
    AudioBufferSourceNode.prototype.start = function () { window.sounds.push('start'); return start.call(this) }
    AudioBufferSourceNode.prototype.stop = function () { window.sounds.push('stop'); return stop.call(this) }
  })
  const soundButton = (page) => page.getByRole('button', { name: 'Sound on' })
  const sounds = (page, wanted) => page.waitForFunction((wanted) => window.sounds.join() === wanted, wanted)

  for (const calm of [false, true])
    test(`sound, ${calm ? 'calm' : '3D'}: off at first, plays in Silence and Race only, with captions`, { reducedMotion: calm ? 'reduce' : 'no-preference' }, async ({ page, fake }) => {
      const asked = []
      page.on('request', (request) => request.url().includes('/audio/') && asked.push(request.url().split('/').pop()))
      fake.reports = [lesson('/audio/before.wav', '/audio/after.wav')]
      fake.sound = tone()
      await listenIn(page)
      await page.route('**/three/world.js*', async (route) => {
        const answer = await route.fetch()
        await route.fulfill({ response: answer, body: (await answer.text()).replace('speak(v) {', 'speak(v) { (window.said ??= []).push(v);') })
      })
      await page.goto(`${SITE}/`)
      await (calm ? isCalm(page) : isOpen(page))
      assert.equal(await page.title(), 'HeardRight')
      await chapter(page, 'Silence').press('Enter')
      await page.waitForFunction(() => document.title === 'Image.')
      await page.waitForTimeout(500)
      assert.deepEqual([asked, await page.evaluate(() => window.sounds)], [[], []], 'nothing before the button')
      await soundButton(page).press('Enter')
      assert.equal(await soundButton(page).getAttribute('aria-pressed'), 'true')
      await sounds(page, 'start')
      const captions = page.locator('#silence .captions')
      await captions.getByText('Telugu lesson').waitFor()
      assert.ok((await captions.innerText()).includes(fake.reports[0].heard_before.content.text.split('\n')[0]))
      if (!calm) await page.waitForFunction(() => Math.max(...window.said) > 0.9)
      await chapter(page, 'Exam').press('Enter')
      await sounds(page, 'start,stop')
      await page.waitForFunction(() => document.title === 'HeardRight')
      if (!calm) assert.equal(await page.evaluate(() => window.said.at(-1)), 0.55, 'the dots rest again')
      await chapter(page, 'Race').press('Enter')
      await sounds(page, 'start,stop,start')
      await page.locator('#race .captions').getByText('Telugu lesson').waitFor()
      assert.deepEqual(asked, ['before.wav', 'after.wav'])
      await soundButton(page).press('Enter')
      await sounds(page, 'start,stop,start,stop')
      assert.equal(await page.locator('.captions').count(), 0)
    })

  test('no sound address, or a sound that fails: silent, and it says so', { reducedMotion: 'reduce' }, async ({ page, fake }) => {
    fake.reports = [lesson(null, '/audio/missing.wav')]
    await listenIn(page)
    await page.goto(`${SITE}/`)
    await isCalm(page)
    await soundButton(page).click()
    for (const name of ['Silence', 'Race']) {
      await chapter(page, name).press('Enter')
      await page.locator(`#${name.toLowerCase()}`).getByText('No audio for this one').waitFor()
    }
    assert.deepEqual(await page.evaluate(() => window.sounds), [])
  })

  for (const calm of [false, true])
    test(`results, ${calm ? 'calm' : '3D'}: real pages and measured numbers, by keyboard`, { reducedMotion: calm ? 'reduce' : 'no-preference' }, async ({ page, fake }) => {
      fake.reports = [...fake.reports, report({ id: 'clix-hare-tortoise' }, { before: 7, after: 93 })]
      fake.stats = { pages_tested: 5, avg_before: 11, avg_after: 77, planted_mistakes: 21, planted_caught: 9, human: null }
      await page.goto(`${SITE}/`)
      await (calm ? isCalm(page) : isOpen(page))
      const results = page.locator('#results')
      const card = results.locator('.results-pages a')
      await card.waitFor()
      assert.equal(await card.count(), 1, 'the sample is not here')
      assert.match((await card.innerText()).replace(/\s+/g, ' '), /Telugu, Class \d+ Before 7 After 93/)
      await results.getByText('5 Telugu pages tested so far.').waitFor()
      const big = results.locator('.results-big')
      await big.first().scrollIntoViewIfNeeded()
      await page.waitForTimeout(1500)
      assert.deepEqual(await big.locator('span[aria-hidden]').allInnerTexts().then((all) => all.map((one) => one.trim())), ['11', '→', '77', '9', '21'])
      await results.getByText('It misses some. That is why a teacher approves every description.').waitFor()
      assert.equal(await results.getByText('Not measured yet').count(), 1, 'the real listeners')
      assert.doesNotMatch(await results.innerText(), /always|100% accurate|every mistake/i)
      assert.deepEqual(await results.locator('.results-pulls a').evaluateAll((all) => all.map((one) => one.href)), [1, 2].map((n) => `https://github.com/saisriram-dev/heardright/pull/${n}`))
      await nothingSideways(page)
      await page.getByRole('link', { name: 'Test a page' }).focus()
      await page.keyboard.press('Tab')
      assert.equal(await card.evaluate((one) => one === document.activeElement), true)
      await page.keyboard.press('Enter')
      await page.waitForURL('**/report/clix-hare-tortoise')
    })

  test('numbers that are null say "Not measured yet"', { reducedMotion: 'reduce' }, async ({ page }) => {
    await page.goto(`${SITE}/`)
    await page.locator('.results-none').nth(2).waitFor()
    assert.deepEqual(await page.locator('.results-none').allInnerTexts(), Array(3).fill('Not measured yet'))
    await page.getByText('No page is ready yet.').waitFor()
  })

  for (const calm of [false, true])
    test(`the last button: ${calm ? 'no circle in the calm version' : 'a circle, under 0.7 seconds'}`, { reducedMotion: calm ? 'reduce' : 'no-preference' }, async ({ page }) => {
      await page.addInitScript(() => {
        const real = document.startViewTransition
        document.startViewTransition = function (work) {
          const move = real.call(this, work)
          move.ready.then(() => { window.circle = { from: performance.now(), name: document.getAnimations().map((one) => one.animationName).join() } })
          move.finished.then(() => { window.circle.ms = performance.now() - window.circle.from })
          return move
        }
      })
      await page.goto(`${SITE}/`)
      await (calm ? isCalm(page) : isOpen(page))
      await page.getByRole('link', { name: 'Test a page' }).press('Enter')
      await page.getByRole('heading', { level: 1, name: 'Test a page' }).waitFor()
      if (calm) return assert.equal(await page.evaluate(() => window.circle), undefined)
      await page.waitForFunction(() => window.circle?.ms)
      const { name, ms } = await page.evaluate(() => window.circle)
      assert.match(name, /circle/)
      assert.ok(ms < 700, `it took ${ms} ms`)
      assert.equal(await page.evaluate(() => document.documentElement.classList.contains('circle')), false)
    })

  for (const calm of [false, true])
    test(`390 wide, ${calm ? 'calm' : '3D'}: nothing runs off the side, and the credit line is there`, { width: 390, height: 844, reducedMotion: calm ? 'reduce' : 'no-preference' }, async ({ page }) => {
      await page.goto(`${SITE}/`)
      await page.getByText(CREDIT).waitFor()
      await nothingSideways(page)
    })

  test('/app, /run and /report never ask for three.js, Lenis or the photos', {}, async ({ page, heavy }) => {
    for (const path of ['/app', '/run/up-00000000000000000000000000000000', '/report/sample-hare-tortoise']) {
      await page.goto(SITE + path)
      await page.locator('h1').waitFor()
    }
    assert.deepEqual(heavy, [])
  })
})
