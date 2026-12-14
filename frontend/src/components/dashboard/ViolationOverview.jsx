import { Link } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import { EmptyState, LoadingState, ErrorState, Icon } from "../UI";
import { MAJOR_THRESHOLD, studentSeverity } from "../../severity";

const LIMIT = 5;
const DAY = 86400000;
const WEEKS = 6;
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
      types: new Map(), latest: record.date, weeks: Array(WEEKS).fill(0),
    };
    for (const type of String(record.violationType || "Unspecified").split(",").map(item => item.trim()).filter(Boolean)) {
      entry.types.set(type, (entry.types.get(type) || 0) + 1);
    }
    if (record.date > entry.latest) entry.latest = record.date;
    const age = daysBetween(record.date, today);
    const week = Math.floor(age / 7);   // 0 = this week (last 7 days)
    if (age >= 0 && week < WEEKS) entry.weeks[WEEKS - 1 - week] += 1;
    students.set(record.studentNumber, entry);
  }
  return [...students.values()]
    .map(entry => ({ ...entry, mainType: [...entry.types.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] || "Unspecified" }))
    .sort((a, b) => b.total - a.total || b.latest.localeCompare(a.latest) || a.name.localeCompare(b.name));
}

// Last 3 weeks vs the 3 weeks before.
function trend(entry) {
  const recent = entry.weeks.slice(WEEKS / 2).reduce((a, b) => a + b, 0);
  const previous = entry.weeks.slice(0, WEEKS / 2).reduce((a, b) => a + b, 0);
  const help = `${recent} in the last 3 weeks vs ${previous} in the 3 weeks before`;
  if (recent > previous) return { icon: "arrow-up-right", text: "Rising", help };
  if (recent < previous) return { icon: "arrow-down-right", text: "Easing", help };
  return { icon: "dash", text: "Steady", help };
}

// Week label for bar i (0 = oldest), e.g. "Nov 24 - Nov 30".
function weekLabel(index) {
  const end = new Date(Date.now() - (WEEKS - 1 - index) * 7 * DAY);
  const start = new Date(end.getTime() - 6 * DAY);
  const fmt = date => date.toLocaleDateString("en-PH", { timeZone: "Asia/Manila", month: "short", day: "numeric" });
  return index === WEEKS - 1 ? `This week (${fmt(start)} - ${fmt(end)})` : `${fmt(start)} - ${fmt(end)}`;
}

// Tiny weekly bar chart: past weeks in a muted gray, this week in the accent.
// All rows share one scale (max) so bar heights compare across students.
function WeeklyBars({ weeks, max }) {
  const width = 8, gap = 3, height = 26, top = 2;
  const total = WEEKS * width + (WEEKS - 1) * gap;
  return <svg className="spark-bars" width={total} height={height} viewBox={`0 0 ${total} ${height}`} role="img"
    aria-label={`Violations per week, last ${WEEKS} weeks: ${weeks.join(", ")}`}>
    <line x1="0" x2={total} y1={height - 0.5} y2={height - 0.5} className="spark-base" />
    {weeks.map((count, index) => {
      const barHeight = count ? Math.max(3, (count / max) * (height - top - 1)) : 0;
      const x = index * (width + gap);
      return <g key={index}>
        <title>{`${weekLabel(index)}: ${count} ${count === 1 ? "violation" : "violations"}`}</title>
        <rect x={x - gap / 2} y="0" width={width + gap} height={height} className="spark-hit" />
        {count > 0 && <rect x={x} y={height - 1 - barHeight} width={width} height={barHeight} rx="2" ry="2"
          className={index === WEEKS - 1 ? "spark-bar spark-now" : "spark-bar"} />}
      </g>;
    })}
  </svg>;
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
  const weekMax = Math.max(1, ...top.flatMap(entry => entry.weeks));
  return <section className="card h-100"><div className="card-body">
    <div className="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-3">
      <h2 className="mb-0">Students with violations</h2>
      {data && <span className="status-badge"><Icon name="people" />{ranked.length} {ranked.length === 1 ? "student" : "students"}</span>}
    </div>
    <ErrorState error={error} />
    {!data && !error ? <LoadingState message="Loading violation overview..." /> : !top.length ? <EmptyState icon="shield-check" title={error ? "Overview unavailable" : "No violations yet"} message="" /> : <>
      <div className="table-responsive"><table className="table overview-table"><thead><tr><th>#</th><th>Student</th><th>Minor violations</th><th>Major eq.</th><th>Status</th><th>Main violation</th><th>Suggested action</th><th>Last 6 weeks</th></tr></thead><tbody>
        {top.map((entry, index) => { const severity = studentSeverity(entry.total); const change = trend(entry); const action = suggestedAction(entry.total); return <tr key={entry.studentNumber} className={`sev-row sev-row-${severity.level}`} title={severity.label}>
          <td><span className={`rank-circle ${index < 3 ? "" : "rank-other"}`} aria-label={`Rank ${index + 1}`}>{index + 1}</span></td>
          <td><Link className="fw-semibold text-decoration-none" to={`/students/${encodeURIComponent(entry.studentNumber)}`}>{entry.name}</Link><div className="small text-muted">{entry.studentNumber} | {entry.college}</div></td>
          <td style={{ minWidth: 150 }}><div className="d-flex align-items-center gap-2"><span className="overview-count">{entry.total}</span><div className="overview-bar flex-grow-1" role="img" aria-label={`${entry.total} of ${highest}, the highest count shown`}><span className={`sev-${severity.level}`} style={{ width: `${highest ? Math.max(6, Math.round(entry.total / highest * 100)) : 0}%` }} /></div></div></td>
          <td className="text-nowrap fw-semibold">{entry.major}</td>
          <td><span className={`sev-badge sev-level-${severity.level}`}>{severity.label}</span></td>
          <td>{entry.mainType}<div className="small text-muted">Last: {shortDate(entry.latest)}</div></td>
          <td><span title={action.help}>{action.text}</span><div className="small text-muted">{action.help}</div></td>
          <td><div className="spark-cell"><WeeklyBars weeks={entry.weeks} max={weekMax} /><span className="overview-trend" title={change.help}><Icon name={change.icon} />{change.text}</span></div></td>
        </tr>; })}
      </tbody></table></div>
    </>}
    <div className="overview-footer"><span className="small text-muted">{top.length ? `Top ${top.length} of ${ranked.length}` : ""}</span><Link to="/students" className="btn btn-outline-primary btn-sm">View all students<Icon name="arrow-right" /></Link></div>
  </div></section>;
}
