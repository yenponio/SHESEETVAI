import { Link } from "react-router-dom";
import { EmptyState, LoadingState, Icon } from "../UI";
import { SeverityDot } from "../Severity";

// Most frequently recorded official violation types for the selected period.
// Every official record is a minor violation in this system (3 minors = 1 major equivalent).
export default function ViolationTypesCard({ data, loading, periodLabel }) {
  const types = data?.violations.top_types || [];
  return <section className="card h-100"><div className="card-body d-flex flex-column">
    <h2 className="mb-1">Most common violations</h2><p className="small text-muted">{periodLabel}: share of all recorded violation types.</p>
    {loading ? <LoadingState message="Loading violations..." /> : !types.length ? <EmptyState icon="journal-check" title="No official violations" message="Nothing recorded for this period." /> :
      <ol className="type-list list-unstyled mb-0">{types.map((item, index) => <li key={item.type}>
        <span className={`rank-circle ${index < 3 ? "" : "rank-other"}`} aria-label={`Rank ${index + 1}`}>{index + 1}</span>
        <div className="flex-grow-1 min-w-0">
          <div className="d-flex justify-content-between gap-2"><strong className="text-truncate">{item.type}</strong><span className="text-nowrap fw-semibold">{item.count} <span className="text-muted fw-normal small">({item.share}%)</span></span></div>
          <div className="d-flex align-items-center gap-2 mt-1"><div className="overview-bar flex-grow-1" role="img" aria-label={`${item.share}% of recorded violation types`}><span className="sev-yellow" style={{ width: `${Math.max(4, item.share)}%` }} /></div>
            <span className="sev-badge sev-level-yellow"><SeverityDot level="yellow" label="Minor violation" />Minor</span></div>
        </div>
      </li>)}</ol>}
    <div className="overview-footer mt-auto"><span className="small text-muted">{data ? `${data.violations.types_total} recorded type mentions` : ""}</span><Link to="/records" className="btn btn-outline-primary btn-sm">View all violations<Icon name="arrow-right" /></Link></div>
  </div></section>;
}
