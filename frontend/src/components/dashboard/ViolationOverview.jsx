import GrowBar from "./GrowBar";
import { Link } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import { EmptyState, LoadingState, ErrorState, Icon } from "../UI";
import { studentSeverity } from "../../severity";

const LIMIT = 5;
const DAY = 86400000;
const WEEKS = 6;
const manilaToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Manila" });
const daysBetween = (from, to) => Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / DAY);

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
// Line sparkline: 6 weekly points on a shared scale, soft fill, this week marked in red.
function WeeklyLine({ weeks, max }) {
  const w = 78, h = 26, padX = 4, padTop = 4, padBottom = 3;
  const step = (w - padX * 2) / (WEEKS - 1);
  const pts = weeks.map((count, i) => [padX + i * step, h - padBottom - (count / max) * (h - padTop - padBottom)]);
  const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x},${y}`).join(" ");
  const area = `${line} L${pts[pts.length - 1][0]},${h - padBottom} L${pts[0][0]},${h - padBottom} Z`;
  const last = pts[pts.length - 1];
  return <svg className="spark-line" width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img"
    aria-label={`Violations per week, last ${WEEKS} weeks: ${weeks.join(", ")}`}>
    <path d={area} className="spark-area" />
    <path d={line} className="spark-stroke" />
    <circle cx={last[0]} cy={last[1]} r="3.5" className="spark-end" />
    {pts.map(([x, y], i) => <g key={i} className="spark-point">
      <title>{`${weekLabel(i)}: ${weeks[i]} ${weeks[i] === 1 ? "violation" : "violations"}`}</title>
      <rect x={x - step / 2} y="0" width={step} height={h} className="spark-hit" />
      <circle cx={x} cy={y} r="3" className="spark-dot" />
    </g>)}
  </svg>;
}


export default function ViolationOverview({ refreshKey = 0 }) {
  const { data, error } = useLiveData("http://127.0.0.1:8000/api/students/records/", refreshKey);
  const ranked = data ? rankStudents(data.records || []) : [];
  const top = ranked.slice(0, LIMIT);
  const highest = top[0]?.total || 0;
  const weekMax = Math.max(1, ...top.flatMap(entry => entry.weeks));
  return <section className="card h-100 dash-card"><div className="card-body">
    <div className="dash-card-head">
      <h2 className="mb-0">Students with violations</h2>
      <Link to="/students" className="btn btn-link btn-sm p-0">View all {ranked.length ? `(${ranked.length})` : ""}<Icon name="arrow-right" /></Link>
    </div>
    <ErrorState error={error} />
    {!data && !error ? <LoadingState message="Loading..." /> : !top.length ? <EmptyState icon="shield-check" title={error ? "Unavailable" : "No violations yet"} message="" /> :
      <div className="table-responsive"><table className="table overview-table dash-table"><thead><tr><th>Student</th><th>Violations</th><th>Status</th><th>Last 6 weeks</th></tr></thead><tbody>
        {top.map((entry, index) => { const severity = studentSeverity(entry.total); const change = trend(entry); return <tr key={entry.studentNumber} className={`sev-row sev-row-${severity.level}`} title={severity.label}>
          <td><Link className="fw-semibold text-decoration-none" to={`/students/${encodeURIComponent(entry.studentNumber)}`}>{entry.name}</Link><div className="small text-muted">{entry.studentNumber} | {entry.college}</div></td>
          <td style={{ minWidth: 130 }}><div className="d-flex align-items-center gap-2"><span className="overview-count">{entry.total}</span><div className="overview-bar flex-grow-1" role="img" aria-label={`${entry.total} of ${highest}, the highest count shown`}><GrowBar className={`sev-${severity.level}`} width={`${highest ? Math.max(6, Math.round(entry.total / highest * 100)) : 0}%`} delay={index * 70} /></div></div></td>
          <td><span className={`sev-badge sev-level-${severity.level}`}>{severity.label}</span></td>
          <td><div className="spark-cell"><WeeklyLine weeks={entry.weeks} max={weekMax} /><span className="overview-trend" title={change.help}><Icon name={change.icon} />{change.text}</span></div></td>
        </tr>; })}
      </tbody></table></div>}
  </div></section>;
}
