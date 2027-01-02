import { useEffect, useState } from 'react'
import dark from './backgrounds/dark.webp'
import exam from './backgrounds/exam.webp'
import field from './backgrounds/field.webp'
import night from './backgrounds/night.webp'
import sea from './backgrounds/sea.webp'
import { useWorldNow, type WorldName } from './world'

const PICTURES: Record<WorldName, string> = { sea, dark, exam, field, night }
const NAMES = Object.keys(PICTURES) as WorldName[]

/** One still picture for each world. The one that is needed loads first, then the others. They fade into each other. */
export default function Background() {
  const world = useWorldNow()
  const [loaded, setLoaded] = useState<WorldName[]>([])
  const [shown, setShown] = useState<WorldName | null>(null)
  // The old picture stays until the new one is here.
  if (world && world !== shown && loaded.includes(world)) setShown(world)

  useEffect(() => {
    if (!world) return
    let current = true
    const load = (name: WorldName) =>
      new Promise<void>((done) => {
        const picture = new Image()
        picture.onload = () => {
          if (current) setLoaded((all) => (all.includes(name) ? all : [...all, name]))
          done()
        }
        picture.onerror = () => done() // the page is dark without it, and everything can still be read
        picture.src = PICTURES[name]
      })
    void load(world).then(() => {
      if (current) NAMES.filter((name) => name !== world).forEach((name) => void load(name))
    })
    return () => {
      current = false
    }
  }, [world])

  if (!world) return null
  return (
    <div className="world" aria-hidden="true">
      {NAMES.map((name) => (
        <i
          key={name}
          data-background={name}
          className={name === shown ? 'on' : ''}
          style={loaded.includes(name) ? { backgroundImage: `url("${PICTURES[name]}")` } : undefined}
        />
      ))}
    </div>
  )
}
