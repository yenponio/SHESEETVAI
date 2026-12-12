import { EmptyState, LoadingState } from "../UI";

// Dress-code compliance from final OSA decisions. Pending (unreviewed) inspections are
// shown separately and never counted as compliant.
export default function ComplianceCard({ data, loading, periodLabel }) {
  const c = data?.compliance;
  const reviewed = c ? c.compliant + c.non_compliant : 0;
  const pct = c?.rate ?? 0;
  return <section className="card h-100"><div className="card-body d-flex flex-column">
    <h2 className="mb-1">Dress-code compliance</h2><p className="small text-muted">{periodLabel}: based on the final OSA decision for each AI inspection.</p>
    {loading ? <LoadingState message="Loading compliance..." /> : !c?.inspections ? <EmptyState icon="camera" title="No inspections" message="No AI inspections were recorded for this period." /> : <>
      <div className="compliance-wrap">
        <div className="donut" role="img" aria-label={c.rate === null ? "No reviewed inspections yet" : `${c.rate}% compliant of ${reviewed} reviewed inspections`}
          style={{ background: reviewed ? `conic-gradient(var(--sev-green) 0 ${pct}%, var(--sev-red) ${pct}% 100%)` : "var(--shesee-bg)" }}>
          <div className="donut-hole"><strong>{c.rate === null ? "-" : `${c.rate}%`}</strong><span>compliant</span></div>
        </div>
        <dl className="metric-details compliance-legend mb-0">
          <div><dt><span className="sev-dot sev-green" aria-hidden="true" />Compliant</dt><dd>{c.compliant}</dd></div>
          <div><dt><span className="sev-dot sev-red" aria-hidden="true" />Non-compliant</dt><dd>{c.non_compliant}</dd></div>
          <div><dt><span className="sev-dot pending-dot" aria-hidden="true" />Pending review</dt><dd>{c.pending}</dd></div>
          <div><dt>Total inspections</dt><dd>{c.inspections}</dd></div>
        </dl>
      </div>
      <p className="small text-muted mt-auto mb-0 pt-3">AI first result: {c.ai_pass} pass, {c.ai_violation} violation. Rate = compliant / reviewed ({reviewed}); pending reviews are excluded.</p>
    </>}
  </div></section>;
}
