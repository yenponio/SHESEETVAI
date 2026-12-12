import { Link } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import { StatusBadge, EmptyState, LoadingState, ErrorState, Icon } from "../UI";
import { STUDENT_API } from "../../api";

const LIMIT = 8;
const OUTCOMES = {
  ENTERED: ["door-open", "Entered campus"],
  DENIED: ["shield-x", "Entry denied"],
  WALKED_AWAY: ["person-walking", "Walked away"],
  CANCELLED: ["x-circle", "Cancelled"],
  UNCERTAIN: ["question-circle", "Passage uncertain"],
};

// One row per recorded ID scan (AccessAttempt), from the existing audit log API.
function result(row) {
  if (OUTCOMES[row.outcome]) return OUTCOMES[row.outcome];
  if (row.gate_phase === "WAITING_OSA") return row.ai_result ? ["hourglass-split", "Awaiting OSA review"] : ["camera", "Inspection in progress"];
  if (row.gate_phase) return ["arrow-repeat", "Gate cycle in progress"];
  return ["dash-circle", "No gate result"];
}

export default function RecentActivity({ refreshKey = 0 }) {
  const { data, error } = useLiveData(`${STUDENT_API}audit/`, refreshKey);
  const rows = data?.results.slice(0, LIMIT) || [];
  return <section className="card h-100"><div className="card-body d-flex flex-column">
    <div className="d-flex justify-content-between align-items-start gap-3 mb-3"><div><h2 className="mb-1">Recent activity</h2><p className="small text-muted mb-0">Latest ID scans with their inspection, OSA decision and gate result.</p></div>
      {data && <span className="status-badge"><Icon name="clock-history" />{data.total} total scans</span>}</div>
    <ErrorState error={error} />
    {!data && !error ? <LoadingState message="Loading activity..." /> : !rows.length ? <EmptyState icon="upc-scan" title={error ? "Activity unavailable" : "No scans recorded yet"} /> :
      <div className="table-responsive"><table className="table overview-table"><thead><tr><th>Student</th><th>AI inspection</th><th>OSA decision</th><th>Result</th><th>Scanned (Manila)</th></tr></thead><tbody>
        {rows.map(row => { const [icon, text] = result(row); return <tr key={row.id}>
          <td><Link className="fw-semibold text-decoration-none" to={`/students/${encodeURIComponent(row.student_number)}`}>{row.name}</Link><div className="small text-muted">{row.student_number}</div></td>
          <td>{row.ai_result ? <StatusBadge icon="camera">{row.ai_result}</StatusBadge> : <span className="small text-muted">None</span>}</td>
          <td className="small">{row.osa_decision ? row.osa_decision.replaceAll("_", " ") : "Not reviewed"}</td>
          <td><StatusBadge icon={icon}>{text}</StatusBadge></td>
          <td className="text-nowrap small">{new Date(row.scan_time).toLocaleString("en-PH", { timeZone: "Asia/Manila", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</td>
        </tr>; })}
      </tbody></table></div>}
    <div className="overview-footer mt-auto"><span className="small text-muted">Showing the latest {rows.length}.</span><Link to="/scan-history" className="btn btn-outline-primary btn-sm">View all activity<Icon name="arrow-right" /></Link></div>
  </div></section>;
}
