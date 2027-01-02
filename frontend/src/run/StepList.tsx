import type { Step } from '../types'
import { STEPS } from './steps'

const STATE: Record<Step['state'], string> = {
  waiting: 'Waiting',
  running: 'Working',
  done: 'Done',
  failed: 'Stopped',
}

/** A screen reader hears each new sentence as it arrives. */
export default function StepList({ steps, stopped }: { steps: Step[]; stopped: boolean }) {
  return (
    <ol aria-live="polite" className="border-t-4 border-ink">
      {steps.map((step, i) => {
        const { name, doing } = STEPS[step.name]
        const running = step.state === 'running'
        const words = step.detail || (running ? doing : '')
        return (
          <li
            key={step.name}
            data-step={step.name}
            data-state={step.state}
            aria-current={running ? 'step' : undefined}
            className={`grid grid-cols-[2.5rem_minmax(0,1fr)] gap-x-3 border-b-2 border-ink px-4 py-4 ${running ? 'bg-ink text-paper' : ''}`}
          >
            <span aria-hidden="true" className="display-type pt-1 text-[2.5rem]">
              {i + 1}
            </span>
            <div>
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <h2 className={running ? 'text-2xl leading-snug font-bold' : 'text-xl font-bold'}>{name}</h2>
                <p>{stopped && step.state === 'waiting' ? 'Not started' : STATE[step.state]}</p>
              </div>
              {words && (
                <p key={words} className={`appear mt-1 ${running || step.detail ? 'text-xl' : ''}`}>
                  {words}
                </p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
