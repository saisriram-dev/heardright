import { useRef, useState } from 'react'
import { fileUrl } from '../api'
import type { Heard } from '../types'

const SPEEDS = [0.75, 1, 1.25, 1.5, 2]

export default function AudioPlayer({ heard }: { heard: Heard }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [broken, setBroken] = useState(false)

  if (!heard.audio_url) return <p>No audio for this one</p>
  if (broken) return <p role="alert">The audio didn't play. You can still read the words below.</p>

  function toggle() {
    const player = audio.current
    if (!player) return
    if (!player.paused) return player.pause()
    player.playbackRate = speed
    // Pressing pause while it loads also lands here, and that is not a problem to report.
    player.play().catch((problem: Error) => problem.name !== 'AbortError' && setBroken(true))
  }

  return (
    <div className="flex flex-wrap items-center gap-6">
      <audio
        ref={audio}
        src={fileUrl(heard.audio_url)}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setBroken(true)}
      />
      <button type="button" onClick={toggle} className="flex min-w-36 items-center gap-3 bg-ink px-6 py-3 text-xl font-bold text-paper">
        <svg viewBox="0 0 20 20" className="size-5" fill="currentColor" aria-hidden="true">
          <path d={playing ? 'M3 2h5v16H3zM12 2h5v16h-5z' : 'M3 1l15 9-15 9z'} />
        </svg>
        {playing ? 'Pause' : 'Play'}
      </button>
      <label className="flex items-center gap-3">
        Speed
        <select
          value={speed}
          onChange={(event) => {
            const wanted = Number(event.target.value)
            setSpeed(wanted)
            if (audio.current) audio.current.playbackRate = wanted
          }}
          className="border-2 border-ink bg-paper px-3 py-2"
        >
          {SPEEDS.map((choice) => (
            <option key={choice} value={choice}>
              {choice}×
            </option>
          ))}
        </select>
      </label>
      {heard.seconds !== null && <p>{Math.round(heard.seconds)} seconds</p>}
    </div>
  )
}
