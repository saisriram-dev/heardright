import { useRef, useState } from 'react'
import { titleLang } from '../languages'
import type { Report } from '../types'
import { useWorld, type WorldName } from '../world'
import Band from './Band'
import ExamTab from './ExamTab'
import FixTab from './FixTab'
import HearsTab from './HearsTab'
import LanguageSwitch from './LanguageSwitch'
import PagePicture from './PagePicture'
import Tabs from './Tabs'
import type { View } from './heardParts'

type TabId = 'hears' | 'exam' | 'fix'

/** Dark while the lesson fails, a field in the morning once she can hear it. */
function worldOf(tab: TabId, view: View, report: Report): WorldName {
  if (tab === 'fix') return 'night'
  if (view === 'after' && report.status_after === 'pass') return 'field'
  return tab === 'exam' ? 'exam' : 'dark'
}

export default function ReportView({
  report,
  onChange,
  seenBefore,
}: {
  report: Report
  onChange: (report: Report) => void
  /** true = the run page has just shown the scores, so they don't roll again */
  seenBefore: boolean
}) {
  const [view, setView] = useState<View>('before')
  const [tab, setTab] = useState<TabId>('hears')
  const [selected, setSelected] = useState<string | null>(null)
  const [adminKey, setAdminKey] = useState('')
  const tabs = useRef<HTMLDivElement>(null)
  useWorld(worldOf(tab, view, report))

  function choose(blockId: string | null) {
    setSelected(blockId)
    if (!blockId) return
    setTab('exam')
    // On a phone the questions are below the picture, so bring them into sight.
    requestAnimationFrame(() => {
      const top = tabs.current?.getBoundingClientRect().top ?? 0
      if (top < 0 || top > window.innerHeight * 0.6) tabs.current?.scrollIntoView()
    })
  }

  const models = Object.entries(report.models_used).filter(([, name]) => name)
  const { title, credit, licence, url, page } = report.source
  const lang = titleLang(title, report.language)

  return (
    <div className="-mx-6 -my-12 pb-8">
      <title>{`${title} | HeardRight`}</title>
      {report.is_sample && (
        <p className="display-type bg-marigold px-[4vw] pt-7 text-ink pb-4 text-[2.25rem] sm:text-5xl/[0.85]">Sample data. Not a real result.</p>
      )}
      <h1 className="sr-only">
        Report: <span lang={lang}>{title}</span>
      </h1>
      <div className="hero">
        <Band report={report} roll={!seenBefore} />
        <div className="hero-meta plate">
          <p>
            <strong>{report.learner.name}.</strong> Barrier: {report.learner.barrier}.
          </p>
          <LanguageSwitch report={report} />
        </div>
      </div>

      <div role="group" aria-label="Show the lesson before or after the fix" className="switch">
        {(['before', 'after'] as const).map((choice) => (
          <button
            key={choice}
            type="button"
            aria-pressed={view === choice}
            onClick={() => setView(choice)}
            className="pill"
          >
            {choice === 'before' ? 'Before' : 'After'}
          </button>
        ))}
      </div>

      <div className="desk">
        <PagePicture report={report} view={view} selected={selected} onSelect={choose} />
        <Tabs
          ref={tabs}
          label="Report"
          open={tab}
          onOpen={setTab}
          tabs={[
            { id: 'hears', name: 'What she hears', content: <HearsTab report={report} view={view} /> },
            {
              id: 'exam',
              name: 'The exam',
              content: <ExamTab report={report} view={view} selected={selected} onShowAll={() => setSelected(null)} />,
            },
            {
              id: 'fix',
              name: 'The fix',
              keep: true,
              content: <FixTab report={report} onChange={onChange} adminKey={adminKey} onAdminKey={setAdminKey} />,
            },
          ]}
        />
      </div>

      <footer className="plate mx-[4vw] py-5">
        <p>
          Page {page} of{' '}
          {/^https?:\/\//.test(url) ? (
            <a href={url} lang={lang} className="underline underline-offset-4">
              {title}
            </a>
          ) : (
            <span lang={lang}>{title}</span>
          )}
          {credit && `. Credit: ${credit}`}
          {licence && `. Licence: ${licence}`}
        </p>
        {models.length > 0 && (
          <dl className="mt-4">
            {models.map(([job, name]) => (
              <div key={job} className="flex flex-wrap gap-x-2">
                <dt className="font-bold first-letter:uppercase">{job}:</dt>
                <dd>{name}</dd>
              </div>
            ))}
          </dl>
        )}
      </footer>
    </div>
  )
}
