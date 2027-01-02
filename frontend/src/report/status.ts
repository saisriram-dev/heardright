import type { CSSProperties } from 'react'

export type Status = 'pass' | 'fail' | 'unknown'

export const statusOf = (passed: boolean | undefined): Status => (passed === undefined ? 'unknown' : passed ? 'pass' : 'fail')

/** Gives an element its colour: red, green, or brown when it is not measured. */
export const colour = (status: Status) => ({ '--c': `var(--${status})` }) as CSSProperties
