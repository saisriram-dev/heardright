// "Calm version, no motion". The visitor's choice is remembered on this device. Reduced motion in the system does the same.
import { useSyncExternalStore } from 'react'

const KEY = 'heardright-calm'
const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
const listeners = new Set<() => void>()
let chosen = false
try {
  chosen = localStorage.getItem(KEY) === '1'
} catch {
  // Storage is switched off. The button still works, it is just not remembered.
}
const mark = () => document.documentElement.classList.toggle('calm', chosen)
mark()

export function setCalm(value: boolean) {
  chosen = value
  mark()
  try {
    if (value) localStorage.setItem(KEY, '1')
    else localStorage.removeItem(KEY)
  } catch {
    // Same as above.
  }
  listeners.forEach((tell) => tell())
}

function listen(tell: () => void) {
  listeners.add(tell)
  reduced.addEventListener('change', tell)
  return () => {
    listeners.delete(tell)
    reduced.removeEventListener('change', tell)
  }
}

/** What the button shows */
export const useCalmChosen = () => useSyncExternalStore(listen, () => chosen)

/** true = nothing may move: the visitor chose it here, or in their system */
export const useStill = () => useSyncExternalStore(listen, () => chosen || reduced.matches)
