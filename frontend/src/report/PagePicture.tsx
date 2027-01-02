import { useState } from 'react'
import { fileUrl } from '../api'
import type { Report } from '../types'
import { figureResult } from './figureResult'
import type { View } from './heardParts'
import Mark from './Mark'

const COLOUR = {
  fail: { box: 'border-fail', label: 'bg-fail text-paper' },
  pass: { box: 'border-pass', label: 'bg-pass text-paper' },
  unknown: { box: 'border-ink', label: 'bg-paper text-ink border-2 border-ink' },
}

export default function PagePicture({
  report,
  view,
  selected,
  onSelect,
}: {
  report: Report
  view: View
  selected: string | null
  onSelect: (blockId: string | null) => void
}) {
  const [broken, setBroken] = useState(false)
  const figures = report.blocks.filter((block) => block.type === 'figure').sort((a, b) => a.order - b.order)

  return (
    <section aria-labelledby="picture-title">
      <h2 id="picture-title" className="sr-only">
        The page
      </h2>
      <div className={broken ? '' : 'relative w-fit border-2 border-ink'}>
        {broken ? (
          <p className="mb-4">The picture of this page didn't load. The rest of the report still works.</p>
        ) : (
          <img
            src={fileUrl(report.page_image_url)}
            alt={`Page ${report.source.page} of ${report.source.title}. Figures on it: ${figures.length}.`}
            className="page-picture"
            onError={() => setBroken(true)}
          />
        )}
        {figures.map((figure, i) => {
          const result = figureResult(report.exam, figure.id, view)
          const [x0, y0, x1, y1] = figure.box
          const on = selected === figure.id
          return (
            <button
              key={figure.id}
              type="button"
              aria-pressed={on}
              onClick={() => onSelect(on ? null : figure.id)}
              className={`figure-box ${broken ? 'mr-3 mb-3' : 'absolute'} ${on ? 'border-[10px]' : 'border-[5px]'} ${COLOUR[result.state].box}`}
              style={
                broken
                  ? undefined
                  : { left: `${x0 * 100}%`, top: `${y0 * 100}%`, width: `${(x1 - x0) * 100}%`, height: `${(y1 - y0) * 100}%` }
              }
            >
              <span
                className={`flex w-fit items-center gap-2 px-3 py-1 font-bold whitespace-nowrap ${
                  broken ? '' : `absolute bottom-full ${x0 > 0.5 ? (on ? '-right-[10px]' : '-right-[5px]') : on ? '-left-[10px]' : '-left-[5px]'}`
                } ${COLOUR[result.state].label}`}
              >
                {result.state !== 'unknown' && <Mark passed={result.state === 'pass'} />}
                <span className="sr-only">
                  Figure {i + 1}: {figure.content.en || <span lang={report.language}>{figure.content.text}</span>}.{' '}
                </span>
                {result.words}
              </span>
            </button>
          )
        })}
      </div>
      <p className="mt-4">
        {figures.length === 0
          ? 'This page has no figures.'
          : 'Choose a box to see only its questions.'}
      </p>
    </section>
  )
}
