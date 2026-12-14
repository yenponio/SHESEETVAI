import { Link } from "react-router-dom";
import { EmptyState, LoadingState, Icon } from "../UI";
import { useCountUp, useEntrance } from "../../hooks/useEntrance";

const R = 52, C = 2 * Math.PI * R;

// Ring chart: green = compliant share of reviewed inspections, red = the rest.
// It sweeps in from zero and the percentage counts up when it first appears.
function Ring({ pct, reviewed, label }) {
  const on = useEntrance();
  const shown = useCountUp(pct ?? 0);
  const green = on && reviewed ? (pct / 100) * C : 0;
  return <div className="ring" role="img" aria-label={label}>
    <svg viewBox="0 0 128 128">
      <circle cx="64" cy="64" r={R} className="ring-track" />
      {reviewed > 0 && <circle cx="64" cy="64" r={R} className="ring-bad" strokeDasharray={`${on ? C - green : 0} ${C}`} strokeDashoffset={-green} />}
      {reviewed > 0 && <circle cx="64" cy="64" r={R} className="ring-good" strokeDasharray={`${green} ${C}`} />}
    </svg>
    <div className="ring-label"><strong>{pct === null ? "-" : `${Math.round(shown)}%`}</strong><span>compliant</span></div>
  </div>;
}

// Dress-code compliance from final decisions (pending inspections shown separately,
// never counted as compliant), with the open lost-ID count below.
export default function ComplianceCard({ data, loading, lostIds }) {
  const c = data?.compliance;
  const reviewed = c ? c.compliant + c.non_compliant : 0;
  return <section className="card h-100 dash-card"><div className="card-body d-flex flex-column">
    <div className="dash-card-head"><h2 className="mb-0">Dress-code compliance</h2></div>
    {loading ? <LoadingState message="Loading..." /> : !c?.inspections ? <EmptyState icon="camera" title="No inspections" message="" /> :
      <div className="compliance-wrap">
        <Ring pct={c.rate} reviewed={reviewed} label={c.rate === null ? "No reviewed inspections yet" : `${c.rate}% compliant of ${reviewed} reviewed inspections`} />
        <dl className="metric-details compliance-legend mb-0">
          <div><dt><span className="sev-dot sev-green" aria-hidden="true" />Compliant</dt><dd>{c.compliant}</dd></div>
          <div><dt><span className="sev-dot sev-red" aria-hidden="true" />Non-compliant</dt><dd>{c.non_compliant}</dd></div>
          <div><dt><span className="sev-dot pending-dot" aria-hidden="true" />Pending review</dt><dd>{c.pending}</dd></div>
          <div className="compliance-total"><dt>Total inspections</dt><dd>{c.inspections}</dd></div>
        </dl>
      </div>}
    <div className="dash-lost mt-auto">
      <span className="stat-icon"><Icon name="person-badge" /></span>
      <div className="flex-grow-1"><div className="small text-muted">Lost IDs (blocked)</div><strong className="dash-lost-count">{lostIds ?? "..."}</strong></div>
      <Link to="/lost-ids" className="btn btn-outline-primary btn-sm">Manage<Icon name="arrow-right" /></Link>
    </div>
  </div></section>;
}
