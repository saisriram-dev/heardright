import { useEffect, useRef, useState } from 'react'
import { useStill } from '../calm'

const ROLL_MS = 900

/** A score that counts up once, when it first appears. Screen readers only get the real score, in the words of "spoken". */
export default function Roll({ score, roll, spoken = `${score} out of 100` }: { score: number; roll: boolean; spoken?: string }) {
  const still = useStill()
  const [part, setPart] = useState(roll && !still ? 0 : 1)
  const done = useRef(part === 1)

  useEffect(() => {
    if (done.current) return
    let frame = 0
    const start = performance.now()
    const step = (now: number) => {
      const time = still ? 1 : Math.min(1, Math.max(0, now - start) / ROLL_MS)
      setPart(1 - (1 - time) ** 3)
      if (time < 1) frame = requestAnimationFrame(step)
      else done.current = true
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [still])

  return (
    <>
      <span aria-hidden="true">{Math.round(score * (still ? 1 : part))}</span>
      <span className="sr-only">{spoken}</span>
    </>
  )
}
