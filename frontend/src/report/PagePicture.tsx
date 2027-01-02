import { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react'
import { fileUrl } from '../api'
import { useStill } from '../calm'
import type { Block, Report } from '../types'
import { figureResult } from './figureResult'
import { figureWords, type View } from './heardParts'
import Mark from './Mark'
import { colour } from './status'

const percent = (part: number) => `${part * 100}%`

function place([x0, y0, x1, y1]: Block['box']): CSSProperties {
  return { left: percent(x0), top: percent(y0), width: percent(x1 - x0), height: percent(y1 - y0) }
}

/** Shows only this block of the page picture, at the place where it stands on the page. */
function cutOut(picture: string, [x0, y0, x1, y1]: Block['box']): CSSProperties {
  const width = x1 - x0
  const height = y1 - y0
  const shift = (from: number, size: number) => percent(size < 1 ? from / (1 - size) : 0)
  return {
    ...place([x0, y0, x1, y1]),
    backgroundImage: `url(${JSON.stringify(picture)})`,
    backgroundSize: `${percent(1 / width)} ${percent(1 / height)}`,
    backgroundPosition: `${shift(x0, width)} ${shift(y0, height)}`,
  }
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
  const [shape, setShape] = useState('1132 / 1600') // until the picture is here
  const [peel, setPeel] = useState(38)
  const sheet = useRef<HTMLDivElement>(null)
  useTilt(sheet)
  const picture = fileUrl(report.page_image_url)
  const figures = report.blocks.filter((block) => block.type === 'figure').sort((a, b) => a.order - b.order)

  const boxes = figures.map((figure, i) => {
    const result = figureResult(report.exam, figure.id, view)
    const on = selected === figure.id
    return (
      <button
        key={figure.id}
        type="button"
        aria-pressed={on}
        onClick={() => onSelect(on ? null : figure.id)}
        className="figure-box"
        data-side={figure.box[0] > 0.5 ? 'right' : 'left'}
        data-loose={broken}
        style={{ ...colour(result.state), ...(!broken && place(figure.box)) }}
      >
        <span>
          {result.state !== 'unknown' && <Mark passed={result.state === 'pass'} />}
          <span className="sr-only">
            Figure {i + 1}: {figure.content.en || <span lang={report.language}>{figure.content.text}</span>}.{' '}
          </span>
          {result.words}
        </span>
      </button>
    )
  })
  const hint = figures.length === 0 ? 'This page has no figures.' : 'Choose a box to see only its questions.'

  return (
    <section aria-labelledby="picture-title" className="sheet-side">
      <h2 id="picture-title" className="sr-only">
        The page
      </h2>
      {broken ? (
        <div className="plate">
          <p className="mb-4">The picture of this page didn't load. The rest of the report still works.</p>
          {boxes}
          <p>{hint}</p>
        </div>
      ) : (
        <>
          <div ref={sheet} className="sheet" style={{ aspectRatio: shape, '--x': `${peel}%` } as CSSProperties}>
            <div className="edge" />
            {/* The tab "What she hears" has the same words for screen readers, in full. */}
            <div className="under" aria-hidden="true">
              {report.blocks
                .filter((block) => block.type !== 'figure')
                .map((block) => (
                  <i key={block.id} style={cutOut(picture, block.box)} />
                ))}
              {figures.map((figure) => {
                const { text, hole } = figureWords(report, figure, view)
                return (
                  <div key={figure.id} lang={report.language} className={hole ? 'hole' : 'told'} style={place(figure.box)}>
                    {text}
                  </div>
                )
              })}
            </div>
            <img
              src={picture}
              alt={`Page ${report.source.page} of ${report.source.title}. Figures on it: ${figures.length}.`}
              className="top"
              onLoad={({ currentTarget: { naturalWidth, naturalHeight } }) => naturalWidth && setShape(`${naturalWidth} / ${naturalHeight}`)}
              onError={() => setBroken(true)}
            />
            {peel > 0 && peel < 100 && <div className="curl" />}
            {boxes}
          </div>
          <div className="peel plate">
            <label htmlFor="peel">Peel the page to see what she gets</label>
            <input
              id="peel"
              type="range"
              min="0"
              max="100"
              value={peel}
              aria-valuetext={`${peel}% of the page is peeled back`}
              onChange={(event) => setPeel(Number(event.target.value))}
            />
            <p>{hint}</p>
          </div>
        </>
      )}
    </section>
  )
}

/** The sheet leans a little towards the pointer. Not on touch screens, and not in the calm version. */
function useTilt(sheet: RefObject<HTMLDivElement | null>) {
  const still = useStill()
  useEffect(() => {
    if (still) return
    let frame = 0
    function lean(x: number, y: number) {
      sheet.current?.style.setProperty('--mx', String(x))
      sheet.current?.style.setProperty('--my', String(y))
    }
    function onMove({ pointerType, clientX, clientY }: PointerEvent) {
      if (pointerType === 'touch') return
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => lean(clientX / window.innerWidth - 0.5, clientY / window.innerHeight - 0.5))
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => {
      window.removeEventListener('pointermove', onMove)
      cancelAnimationFrame(frame)
      lean(0, 0)
    }
  }, [still, sheet])
}
