// Which background the page stands in. A page that asks for none keeps the plain white look.
import { useLayoutEffect, useSyncExternalStore } from 'react'

export type WorldName = 'sea' | 'dark' | 'exam' | 'field' | 'night'

let now: WorldName | null = null
const listeners = new Set<() => void>()

function set(name: WorldName | null) {
  now = name
  if (name) document.documentElement.dataset.world = name
  else delete document.documentElement.dataset.world
  listeners.forEach((tell) => tell())
}

export function useWorld(name: WorldName | null) {
  useLayoutEffect(() => {
    set(name)
    return () => set(null)
  }, [name])
}

export const useWorldNow = () =>
  useSyncExternalStore(
    (tell) => {
      listeners.add(tell)
      return () => listeners.delete(tell)
    },
    () => now,
  )
