import type { Report } from '../types'
import FixedLesson from './FixedLesson'
import OneFix from './OneFix'
import RealListeners from './RealListeners'

export default function FixTab({
  report,
  onChange,
  adminKey,
  onAdminKey,
}: {
  report: Report
  onChange: (report: Report) => void
  /** Kept in memory by the page. It is never saved anywhere. */
  adminKey: string
  onAdminKey: (key: string) => void
}) {
  return (
    <div className="space-y-8">
      {report.fixes.length === 0 && <p className="paper text-xl">No description has been written for this page yet.</p>}
      {report.fixes.map((fix) => (
        <OneFix key={fix.block_id} fix={fix} report={report} onChange={onChange} adminKey={adminKey} onAdminKey={onAdminKey} />
      ))}
      <RealListeners reportId={report.id} />
      <FixedLesson report={report} />
    </div>
  )
}
