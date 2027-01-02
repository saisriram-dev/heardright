// The real lesson sound on the landing page: what she hears before the fix (Silence) and after it (Race).
// Off until the visitor presses "Sound on". Then it plays only while they stand in one of those two worlds.
import { useEffect, useRef, useState } from 'react'
import { fileUrl, getReport } from '../api'
import type { Report } from '../types'

export type Lesson = 'before' | 'after'
const REPORT = 'clix-hare-tortoise'
/** How loud the dots in world.js are when nothing plays. The same number world.js starts with. */
const REST = 0.55

/** place = the lesson of the world the visitor is in, or null. onMoment gets the loudness, and how far the sound is (both 0 to 1). */
export function useLessonSound(place: Lesson | null, onMoment: (loudness: number, part: number) => void) {
  const [on, setOn] = useState(false)
  const [report, setReport] = useState<Report | null>(null)
  const [failed, setFailed] = useState<Lesson | 'both' | null>(null)
  const speaker = useRef<AudioContext>(null)
  const sounds = useRef(new Map<string, Promise<AudioBuffer>>())
  const tell = useRef(onMoment)
  useEffect(() => void (tell.current = onMoment))

  function toggle() {
    // Browsers only allow sound that starts from a press. So the speaker is opened right here.
    if (!on) {
      try {
        speaker.current ??= new AudioContext()
        speaker.current.resume().catch(() => {})
      } catch {
        // No sound on this device. The captions still work, and they say so.
      }
    }
    setFailed(null)
    setOn(!on)
  }

  /** Each sound is fetched once. One that failed is tried again the next time. */
  function load(address: string, out: AudioContext) {
    const saved = sounds.current.get(address)
    if (saved) return saved
    const sound = fetch(fileUrl(address)).then(async (answer) => {
      if (!answer.ok) throw new Error('The sound did not load.')
      return out.decodeAudioData(await answer.arrayBuffer())
    })
    sounds.current.set(address, sound)
    sound.catch(() => sounds.current.delete(address))
    return sound
  }

  // Get both sounds ready right after the press. Doing it at the door of a world makes the scroll stop for a moment.
  useEffect(() => {
    const out = speaker.current
    if (!on || !report || !out) return
    const addresses = [report.heard_before.audio_url, report.heard_after?.audio_url]
    for (const address of addresses) if (address) load(address, out).catch(() => {})
  }, [on, report])

  useEffect(
    () => () => {
      speaker.current?.close().catch(() => {})
      speaker.current = null
    },
    [],
  )

  useEffect(() => {
    if (!on || report) return
    let current = true
    getReport(REPORT).then(
      (loaded) => current && setReport(loaded),
      () => current && setFailed('both'),
    )
    return () => {
      current = false
    }
  }, [on, report])

  useEffect(() => {
    if (!on || !place || !report) return
    const address = report[`heard_${place}`]?.audio_url
    const out = speaker.current
    setFailed(null)
    if (!address || !out) return setFailed(place)
    const leave = new AbortController()
    let source: AudioBufferSourceNode | null = null
    let frame = 0

    load(address, out).then(
      (sound) => {
        if (leave.signal.aborted) return
        const meter = out.createAnalyser()
        meter.fftSize = 1024
        const wave = new Float32Array(meter.fftSize)
        source = out.createBufferSource()
        source.buffer = sound
        source.connect(meter).connect(out.destination)
        const start = out.currentTime
        source.start()
        source.onended = () => {
          cancelAnimationFrame(frame)
          if (!leave.signal.aborted) tell.current(REST, 1)
        }
        const follow = () => {
          meter.getFloatTimeDomainData(wave)
          const loudness = Math.sqrt(wave.reduce((sum, value) => sum + value * value, 0) / wave.length)
          // Speech is about 0.05 to 0.25 on this scale, so four times that fills 0 to 1.
          tell.current(Math.min(1, loudness * 4), (out.currentTime - start) / sound.duration)
          frame = requestAnimationFrame(follow)
        }
        follow()
      },
      () => !leave.signal.aborted && setFailed(place),
    )
    return () => {
      leave.abort()
      cancelAnimationFrame(frame)
      source?.stop()
      tell.current(REST, 0)
    }
  }, [on, place, report])

  return { on, toggle, report, failed }
}
