// The last button opens /app like a circle that grows from the button. The times are in landing.css.

/** go = changes the page, and finishes when the new page is there. */
export function openLikeACircle(button: HTMLElement, go: () => Promise<void>) {
  if (!document.startViewTransition) return void go()
  const box = button.getBoundingClientRect()
  const x = box.left + box.width / 2
  const y = box.top + box.height / 2
  const root = document.documentElement
  root.style.setProperty('--circle-x', `${x}px`)
  root.style.setProperty('--circle-y', `${y}px`)
  root.style.setProperty('--circle-r', `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`)
  root.classList.add('circle')
  const clean = () => root.classList.remove('circle')
  const move = document.startViewTransition(go)
  move.ready.catch(() => {}) // the browser skipped the circle. The page still changes.
  move.finished.then(clean, clean)
}
