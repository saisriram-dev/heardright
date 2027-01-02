/** A tick or a cross. The words beside it always say the same thing. */
export default function Mark({ passed }: { passed: boolean }) {
  return (
    <svg viewBox="0 0 20 20" className="inline-block size-[0.9em] shrink-0" fill="none" stroke="currentColor" strokeWidth="4" aria-hidden="true">
      <path d={passed ? 'M2 11l5 5L18 4' : 'M3 3l14 14M17 3L3 17'} />
    </svg>
  )
}
