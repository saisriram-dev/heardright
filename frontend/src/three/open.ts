// Connects the finished 3D world (world.js) to the landing page. three.js, Lenis and the photos are only fetched in here,
// when the landing page asks for them. The other pages never download them.
import type Lenis from 'lenis'
import type { Theme, World } from './world'
import night from './photos/night_sky.hdr.jpg'
import pageRight from './photos/page_83.webp'
import pageLeft from './photos/page_87.webp'
import field from './photos/sunrise_field.hdr.jpg'

const PHOTOS = { field, night, pageLeft, pageRight }
/** The four photos, world.js and Lenis */
export const FILES = Object.keys(PHOTOS).length + 2
// Long on purpose: slow internet alone must not switch anybody to the calm version.
const LONGEST_WAIT = 25000
// The places that freeze when they are drawn for the first time: the five transitions, and the exam.
const REHEARSAL = [0.16, 0.38, 0.555, 0.62, 0.71, 0.915]
// None is started after this time, counted from when the files are in. So slow internet does not make the scroll worse.
// A lower number opens the page sooner, but then a world can freeze in the first scroll.
const LAST_REHEARSAL = 9000

interface Options {
  /** The canvas goes in here. It is made new each time, because a canvas cannot be used again after dispose(). */
  host: HTMLElement
  /** Where the visitor is now, 0 to 1 */
  progress: () => number
  onTheme: (name: Theme) => void
  /** One more file is in */
  onFile: () => void
  onReady: () => void
  /** Too slow, or broken. Everything is already cleaned up when this is called. */
  onFail: () => void
}

export interface Opened {
  setProgress: (value: number) => void
  /** How loud the dots in the Silence world are, 0 to 1 */
  speak: (loudness: number) => void
  /** Smooth when Lenis is here. Before that, a jump. */
  scrollTo: (top: number, smooth: boolean) => void
  close: () => void
}

/**
 * The two skies carry a "Content Credentials" label (who made the file) in front of the picture. The loader in three.js
 * counts from the start of the file, so with the label it looks in the wrong place. The files keep their label.
 * Only the copy that goes to the loader starts after it.
 */
async function withoutLabel(photo: Blob) {
  const bytes = new DataView(await photo.arrayBuffer())
  if (bytes.getUint16(0) !== 0xffd8) return photo // not a JPEG
  let start = 2
  while (bytes.getUint16(start) === 0xffeb) start += 2 + bytes.getUint16(start + 2)
  return start === 2 ? photo : new Blob([photo.slice(0, 2), photo.slice(start)], { type: photo.type })
}

/** world.ready also finishes when a photo is missing. So we fetch the photos ourselves, to know if one failed. */
async function fetchPhotos(signal: AbortSignal, addresses: string[], onFile: () => void) {
  const load = async (url: string) => {
    const answer = await fetch(url, { signal })
    if (!answer.ok) throw new Error(`A photo did not load: ${url}`)
    const photo = await withoutLabel(await answer.blob())
    ;(await createImageBitmap(photo)).close() // a broken picture stops here, with an error
    const address = URL.createObjectURL(photo)
    addresses.push(address)
    onFile()
    return address
  }
  const names = Object.keys(PHOTOS) as (keyof typeof PHOTOS)[]
  const loaded = await Promise.all(names.map((name) => load(PHOTOS[name])))
  return Object.fromEntries(names.map((name, i) => [name, loaded[i]])) as typeof PHOTOS
}

const nextFrame = () => new Promise((done) => requestAnimationFrame(done))

export function open3d({ host, progress, onTheme, onFile, onReady, onFail }: Options): Opened {
  const stop = new AbortController()
  const addresses: string[] = []
  let closed = false
  let timer = 0
  let canvas: HTMLCanvasElement | null = null
  let world: World | null = null
  let lenis: Lenis | null = null

  function close() {
    if (closed) return
    closed = true
    clearTimeout(timer)
    listenForErrors(false)
    stop.abort()
    lenis?.destroy()
    world?.dispose()
    // Give the graphics memory back now. Browsers only allow a few 3D pictures at the same time.
    canvas?.getContext('webgl2')?.getExtension('WEBGL_lose_context')?.loseContext()
    canvas?.remove()
    addresses.forEach((address) => URL.revokeObjectURL(address))
  }

  function fail(reason: unknown) {
    if (closed) return
    console.warn('The 3D did not open. Showing the calm version.', reason)
    close()
    onFail()
  }

  // A sky that cannot be read throws inside world.js, where nobody catches it, and world.ready then waits for ever.
  const broke = (event: ErrorEvent | PromiseRejectionEvent) => fail('reason' in event ? event.reason : event.error)
  function listenForErrors(on: boolean) {
    const change = on ? window.addEventListener : window.removeEventListener
    change('error', broke)
    change('unhandledrejection', broke)
  }

  async function start() {
    // Two frames: the first words are on the screen before anything heavy starts.
    await nextFrame()
    await nextFrame()
    if (closed) return
    timer = window.setTimeout(() => fail('It took more than 25 seconds.'), LONGEST_WAIT)
    const count = <T,>(file: T) => {
      if (!closed) onFile()
      return file
    }
    const [{ createWorld }, { default: Lenis }, photos] = await Promise.all([
      import('./world.js').then(count),
      import('lenis').then(count),
      fetchPhotos(stop.signal, addresses, () => count(null)),
      // The 3D writes on its glass slabs with this font.
      document.fonts.load('800 40px "Anek Telugu Variable"').catch(() => null), // without it, another font is used
    ])
    if (closed) return
    const filesIn = performance.now()
    canvas = document.createElement('canvas')
    canvas.setAttribute('aria-hidden', 'true')
    canvas.addEventListener('webglcontextlost', () => fail('The graphics card stopped.'))
    host.append(canvas)
    listenForErrors(true)
    world = createWorld(canvas, photos)
    world.onTheme = onTheme
    world.jump(progress())
    lenis = new Lenis({ autoRaf: true })
    await world.ready
    if (closed) return
    clearTimeout(timer)
    listenForErrors(false)
    // A world freezes the picture for up to a second when it is drawn for the first time. So each one is drawn once
    // behind the loading screen. On a slow computer we skip the rest and open anyway.
    for (const stop of REHEARSAL) {
      if (performance.now() - filesIn > LAST_REHEARSAL) break
      world.jump(stop)
      await nextFrame()
      if (closed) return
    }
    world.jump(progress())
    await nextFrame()
    if (!closed) onReady()
  }
  start().catch(fail)

  return {
    setProgress: (value) => world?.setProgress(value),
    speak: (loudness) => world?.speak(loudness),
    scrollTo: (top, smooth) => {
      if (lenis) lenis.scrollTo(top, { immediate: !smooth })
      else window.scrollTo({ top, behavior: 'instant' })
    },
    close,
  }
}
