import { setCalm, useCalmChosen } from './calm'

export default function CalmButton() {
  const calm = useCalmChosen()
  return (
    <button type="button" aria-pressed={calm} onClick={() => setCalm(!calm)} className="pill">
      Calm version, no motion
    </button>
  )
}
