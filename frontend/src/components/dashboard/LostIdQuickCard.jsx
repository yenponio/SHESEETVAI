import { Link } from "react-router-dom";
import { Icon } from "../UI";

// Count of IDs blocked because they were reported lost. Not a dress-code status.
export default function LostIdQuickCard({ system }) {
  const open = system.data?.lost_ids_open;
  return <section className="card"><div className="card-body">
    <div className="d-flex align-items-center gap-3">
      <span className="stat-icon"><Icon name="person-badge" /></span>
      <div className="flex-grow-1"><p className="stat-label mb-1">Lost IDs - access blocked</p><div className="metric-value">{system.error ? "Unavailable" : open ?? "..."}</div></div>
      <Link to="/lost-ids" className="btn btn-outline-primary btn-sm">Manage<Icon name="arrow-right" /></Link>
    </div>
    <p className="small text-muted mt-2 mb-0">IDs reported lost are rejected at the scanner until marked found or replaced. This is separate from dress-code violations.</p>
  </div></section>;
}
