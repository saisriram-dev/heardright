import { useRef, useState } from 'react'
import { titleLang } from '../languages'
import type { Report } from '../types'
import Band from './Band'
import ExamTab from './ExamTab'
import FixTab from './FixTab'
import HearsTab from './HearsTab'
import LanguageSwitch from './LanguageSwitch'
import PagePicture from './PagePicture'
import Tabs from './Tabs'
import type { View } from './heardParts'

type TabId = 'hears' | 'exam' | 'fix'

export default function ReportView({ report, onChange }: { report: Report; onChange: (report: Report) => void }) {
  const [view, setView] = useState<View>('before')
  const [tab, setTab] = useState<TabId>('hears')
  const [selected, setSelected] = useState<string | null>(null)
  const [adminKey, setAdminKey] = useState('')
  const tabs = useRef<HTMLDivElement>(null)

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
    <div className="-mx-6 -mt-12">
      <title>{`${title} | HeardRight`}</title>
      {report.is_sample && (
        <p className="display-type bg-marigold px-6 pt-7 pb-4 text-[2.25rem] sm:text-5xl/[0.85]">Sample data. Not a real result.</p>
      )}
      <h1 className="sr-only">
        Report: <span lang={lang}>{title}</span>
      </h1>
      <Band report={report} />

      <div className="flex flex-wrap items-center justify-between gap-x-12 gap-y-4 px-6 py-6">
        <p className="text-xl">
          <strong>{report.learner.name}.</strong> Barrier: {report.learner.barrier}.
        </p>
        <LanguageSwitch report={report} />
      </div>

      <div role="group" aria-label="Show the lesson before or after the fix" className="sticky top-0 z-20 flex border-y-4 border-ink bg-paper">
        {(['before', 'after'] as const).map((choice) => (
          <button
            key={choice}
            type="button"
            aria-pressed={view === choice}
            onClick={() => setView(choice)}
            className={`flex-1 px-6 py-3 text-xl font-bold transition-colors duration-200 focus-visible:-outline-offset-8 ${
              view === choice ? 'bg-ink text-paper focus-visible:outline-marigold' : 'hover:underline'
            }`}
          >
            {choice === 'before' ? 'Before' : 'After'}
          </button>
        ))}
      </div>

      <div className="grid gap-12 px-6 py-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="self-start lg:sticky lg:top-24">
          <PagePicture report={report} view={view} selected={selected} onSelect={choose} />
        </div>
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
              content: <ExamTab report={report} selected={selected} onShowAll={() => setSelected(null)} />,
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

      <footer className="border-t-4 border-ink px-6 py-8">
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
