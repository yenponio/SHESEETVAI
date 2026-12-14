import { Icon } from "../UI";
import CountUp from "./CountUp";

// Headline statistic with a few labelled sub-values; every value comes from the API.
export default function MetricCard({ title, value, icon, caption, line, details = [], loading = false, unavailable = false }) {
  const shown = unavailable ? "Unavailable" : loading ? "..." : value;
  return <div className="card h-100 metric-card"><div className="card-body">
    <div className="d-flex justify-content-between align-items-start gap-2">
      <p className="stat-label mb-1">{title}</p><span className="stat-icon metric-icon"><Icon name={icon} /></span>
    </div>
    <div className="metric-value" aria-live="polite">{unavailable || loading ? shown : <CountUp value={shown} />}</div>
    {caption && <p className="stat-help mb-2">{caption}</p>}
    {line && <p className="metric-line mb-0">{unavailable || loading ? "-" : line}</p>}
    {details.length > 0 && <dl className="metric-details mb-0">{details.map(([label, detail, dot]) => <div key={label}>
      <dt>{dot && <span className={`sev-dot sev-${dot}`} aria-hidden="true" />}{label}</dt><dd>{unavailable || loading ? "-" : detail}</dd>
    </div>)}</dl>}
  </div></div>;
}
