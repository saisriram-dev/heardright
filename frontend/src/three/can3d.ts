/** false = this device gets the calm version by itself: no WebGL 2, or a phone with 4 GB memory or less. */
export function can3d(): boolean {
  // Only Chrome, Edge and Samsung tell us the memory. Where it is unknown, the time limit in open.ts still protects the visitor.
  const memory = (navigator as Navigator & { deviceMemory?: number }).deviceMemory
  const phone = window.matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 800
  if (phone && memory !== undefined && memory <= 4) return false
  try {
    const test = document.createElement('canvas').getContext('webgl2')
    test?.getExtension('WEBGL_lose_context')?.loseContext()
    return test !== null
  } catch {
    return false
  }
}
