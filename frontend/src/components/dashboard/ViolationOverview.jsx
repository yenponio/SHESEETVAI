import { Link } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import { EmptyState, LoadingState, ErrorState, Icon } from "../UI";
import { MAJOR_THRESHOLD, studentSeverity } from "../../severity";

const LIMIT = 5;
const DAY = 86400000;
const manilaToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Manila" });
const daysBetween = (from, to) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / DAY);
const shortDate = value => new Date(`${value}T00:00:00+08:00`).toLocaleDateString("en-PH", { timeZone: "Asia/Manila", month: "short", day: "numeric", year: "numeric" });

// Group official records (one record = one minor) by student. All values come from the records API.
function rankStudents(records) {
  const today = manilaToday();
  const students = new Map();
  for (const record of records) {
    const entry = students.get(record.studentNumber) || {
      studentNumber: record.studentNumber, name: record.name, college: record.college,
      total: record.total_minor_offenses ?? 0, major: record.equivalent_major_offenses ?? 0,
      types: new Map(), latest: record.date, recent: 0, previous: 0,
    };
    for (const type of String(record.violationType || "Unspecified").split(",").map(item => item.trim()).filter(Boolean)) {
      entry.types.set(type, (entry.types.get(type) || 0) + 1);
    }
    if (record.date > entry.latest) entry.latest = record.date;
    const age = daysBetween(record.date, today);
    if (age >= 0 && age < 30) entry.recent += 1;
    else if (age >= 30 && age < 60) entry.previous += 1;
    students.set(record.studentNumber, entry);
  }
  return [...students.values()]
    .map(entry => ({ ...entry, mainType: [...entry.types.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] || "Unspecified" }))
    .sort((a, b) => b.total - a.total || b.latest.localeCompare(a.latest) || a.name.localeCompare(b.name));
}

function trend(entry) {
  if (entry.recent > entry.previous) return { className: "trend-up", icon: "arrow-up-right", text: "Rising", help: `${entry.recent} in the last 30 days vs ${entry.previous} in the 30 days before` };
  if (entry.recent < entry.previous) return { className: "trend-down", icon: "arrow-down-right", text: "Falling", help: `${entry.recent} in the last 30 days vs ${entry.previous} in the 30 days before` };
  return { className: "trend-flat", icon: "dash", text: "Stable", help: entry.recent ? `${entry.recent} in each of the last two 30-day periods` : "No change across the last two 30-day periods" };
}

function suggestedAction(total) {
  if (total >= MAJOR_THRESHOLD) return { text: "OSA follow-up", help: `${Math.floor(total / MAJOR_THRESHOLD)} major equivalent(s) reached` };
  const left = MAJOR_THRESHOLD - total;
  return { text: "Monitor", help: `${left} more minor ${left === 1 ? "violation" : "violations"} to a major equivalent` };
}

export default function ViolationOverview({ refreshKey = 0 }) {
  const { data, error } = useLiveData("http://127.0.0.1:8000/api/students/records/", refreshKey);
  const ranked = data ? rankStudents(data.records || []) : [];
  const top = ranked.slice(0, LIMIT);
  const highest = top[0]?.total || 0;
  return <section className="card h-100"><div className="card-body">
    <div className="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-3">
      <div><h2 className="mb-1">Student violation overview</h2><p className="small text-muted mb-0">Students ranked by accumulated official minor violations. 3 minors = 1 major equivalent.</p></div>
      {data && <span className="status-badge"><Icon name="people" />{ranked.length} {ranked.length === 1 ? "student" : "students"} with official records</span>}
    </div>
    <ErrorState error={error} />
    {!data && !error ? <LoadingState message="Loading violation overview..." /> : !top.length ? <EmptyState icon="shield-check" title={error ? "Overview unavailable" : "No official violations yet"} message={error ? "" : "Students appear here after an OSA-confirmed violation with sensor-confirmed entry."} /> : <>
      <div className="table-responsive"><table className="table overview-table"><thead><tr><th>#</th><th>Student</th><th>Minor violations</th><th>Major eq.</th><th>Status</th><th>Main violation</th><th>Suggested action</th><th>Trend (30 days)</th></tr></thead><tbody>
        {top.map((entry, index) => { const severity = studentSeverity(entry.total); const change = trend(entry); const action = suggestedAction(entry.total); return <tr key={entry.studentNumber} className={`sev-row sev-row-${severity.level}`} title={severity.label}>
          <td><span className={`rank-circle ${index < 3 ? "" : "rank-other"}`} aria-label={`Rank ${index + 1}`}>{index + 1}</span></td>
          <td><Link className="fw-semibold text-decoration-none" to={`/students/${encodeURIComponent(entry.studentNumber)}`}>{entry.name}</Link><div className="small text-muted">{entry.studentNumber} | {entry.college}</div></td>
          <td style={{ minWidth: 150 }}><div className="d-flex align-items-center gap-2"><span className="overview-count">{entry.total}</span><div className="overview-bar flex-grow-1" role="img" aria-label={`${entry.total} of ${highest}, the highest count shown`}><span className={`sev-${severity.level}`} style={{ width: `${highest ? Math.max(6, Math.round(entry.total / highest * 100)) : 0}%` }} /></div></div></td>
          <td className="text-nowrap fw-semibold">{entry.major}</td>
          <td><span className={`sev-badge sev-level-${severity.level}`}>{severity.label}</span></td>
          <td>{entry.mainType}<div className="small text-muted">Last: {shortDate(entry.latest)}</div></td>
          <td><span title={action.help}>{action.text}</span><div className="small text-muted">{action.help}</div></td>
          <td><span className={`overview-trend ${change.className}`} title={change.help}><Icon name={change.icon} />{change.text}</span></td>
        </tr>; })}
      </tbody></table></div>
    </>}
    <div className="overview-footer"><span className="small text-muted">{top.length ? `Bar length is relative to the highest count shown (${highest}). Showing top ${top.length} of ${ranked.length}.` : `Accumulated official history (${data?.academic_period ? data.academic_period.label : "all time"}).`}</span><Link to="/students" className="btn btn-outline-primary btn-sm">View all students<Icon name="arrow-right" /></Link></div>
  </div></section>;
}
