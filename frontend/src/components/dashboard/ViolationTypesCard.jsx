import { Link } from "react-router-dom";
import { EmptyState, LoadingState, Icon } from "../UI";
import GrowBar from "./GrowBar";

// Most frequently recorded violation types for the selected period.
export default function ViolationTypesCard({ data, loading }) {
  const types = data?.violations.top_types || [];
  return <section className="card h-100 dash-card"><div className="card-body">
    <div className="dash-card-head">
      <h2 className="mb-0">Most common violations</h2>
      <Link to="/records" className="btn btn-link btn-sm p-0">View all<Icon name="arrow-right" /></Link>
    </div>
    {loading ? <LoadingState message="Loading..." /> : !types.length ? <EmptyState icon="journal-check" title="No violations yet" message="" /> :
      <ol className="dash-types list-unstyled mb-0">{types.map((item, index) => <li key={item.type}>
        <div className="d-flex justify-content-between gap-2"><span className="text-truncate fw-semibold">{item.type}</span><span className="text-nowrap fw-semibold">{item.count} <span className="text-muted fw-normal small">({item.share}%)</span></span></div>
        <div className="overview-bar mt-1" role="img" aria-label={`${item.share}% of recorded violation types`}><GrowBar className="sev-yellow" width={`${Math.max(4, item.share)}%`} delay={index * 70} /></div>
      </li>)}</ol>}
  </div></section>;
}
