import { useSyncExternalStore } from 'react'
import { isWaking, onWakingChange } from './api'

/** The box is always on the page, so a screen reader announces the words when they appear. */
export default function WakingNotice() {
  const waking = useSyncExternalStore(onWakingChange, isWaking)
  return (
    <div role="status">
      {waking && <p className="bg-marigold px-6 py-3 text-ink">Waking the server up. This can take a minute.</p>}
    </div>
  )
}
