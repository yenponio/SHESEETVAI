import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import useLiveData from "../hooks/useLiveData";
import ReportLostIdModal from "../components/ReportLostIdModal";
import StudentFormModal from "../components/StudentFormModal";
import ViolationEvidenceModal from "../components/ViolationEvidenceModal";
import { PageHeading, Detail, ErrorState, EmptyState, LoadingState, StatusBadge, Icon } from "../components/UI";
import { decisionLabel } from "../decisions";

const API = "http://127.0.0.1:8000/api/students/";
const RECENT = 5;
const when = value => new Date(value).toLocaleString("en-PH", { timeZone: "Asia/Manila", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const OUTCOMES = { ENTERED: "Entered", DENIED: "Denied", WALKED_AWAY: "Did not enter", CANCELLED: "Cancelled", PENDING: "In progress" };

// One-screen student profile: photo and details, counts, then the latest violations and entries.
export default function StudentProfile() {
  const { studentNumber } = useParams();
  const navigate = useNavigate();
  const roster = useLiveData(API);
  const records = useLiveData(`${API}records/`);
  const entries = useLiveData(`${API}audit/?student_number=${encodeURIComponent(studentNumber)}`);
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState(null);   // { row, at }: just-saved info shown until the roster poll catches up
  const [reporting, setReporting] = useState(false);
  const [reported, setReported] = useState(null);
  const [evidence, setEvidence] = useState(null);
  const fresh = roster.data?.find(item => item.student_number === studentNumber);
  const student = saved?.row.student_number === studentNumber && (!fresh || !roster.updatedAt || saved.at > roster.updatedAt) ? saved.row : fresh;
  function onSaved(row) {
    setSaved({ row, at: new Date() });
    if (row.student_number !== studentNumber) navigate(`/students/${encodeURIComponent(row.student_number)}`, { replace: true });
  }
  const history = records.data?.records.filter(item => item.studentNumber === studentNumber) || [];
  // A just-filed report shows immediately; the roster poll confirms it within seconds.
  const lostId = student?.lost_id || (reported?.student_number === studentNumber ? reported : null);
  const photo = student?.profile_picture || student?.id_front;
  const stats = [["Minor violations", student?.offense_counts?.total_minor_offenses], ["Major offenses", student?.offense_counts?.equivalent_major_offenses],
    ["Scans", entries.data?.total], ["Entries", entries.data?.entered_total]];

  return <>
    <PageHeading title={student?.full_name || "Student profile"}><div className="d-flex flex-wrap gap-2">
      <Link to="/students" className="btn btn-outline-primary"><Icon name="arrow-left" />Students</Link>
      {student && <button className="btn btn-primary" onClick={() => setEditing(true)}><Icon name="pencil-square" />Edit info</button>}
    </div></PageHeading>
    <ErrorState error={roster.error || records.error || entries.error} />
    {!roster.data && !roster.error ? <LoadingState /> : !student ? <EmptyState title="Student not found" /> : <>
      <section className="card mb-3"><div className="card-body profile-card">
        <div className="profile-photo">{photo ? <img src={photo} alt={`Photo of ${student.full_name}`} /> : <Icon name="person" />}</div>
        <dl className="detail-list profile-details">
          <Detail label="Student ID">{student.student_number}</Detail>
          <Detail label="Barcode">{student.barcode_hidden ? "Hidden" : student.barcode || "Not recorded"}</Detail>
          <Detail label="School">{student.college}</Detail>
          <Detail label="Email">{student.email || "Not recorded"}</Detail>
          <Detail label="Course / Program">{student.course || "Not recorded"}</Detail>
          <Detail label="Year level">{student.year_level || "Not recorded"}</Detail>
          <Detail label="ID card">{lostId ? <StatusBadge icon="slash-circle" strong>Lost - blocked</StatusBadge> : "Active"}</Detail>
          <Detail label="Lost ID">{lostId
            ? <Link className="btn btn-outline-primary btn-sm" to="/lost-ids"><Icon name="person-badge" />Manage</Link>
            : <button className="btn btn-outline-primary btn-sm" onClick={() => setReporting(true)}><Icon name="exclamation-triangle" />Report lost ID</button>}</Detail>
        </dl>
        <div className="profile-stats">{stats.map(([label, value]) => <div key={label} className="profile-stat"><span>{label}</span><strong>{value ?? "-"}</strong></div>)}</div>
      </div></section>

      <div className="row g-3">
        <div className="col-xl-7"><section className="card h-100 dash-card"><div className="card-body">
          <div className="dash-card-head"><h2 className="mb-0">Recent violations</h2>{history.length > RECENT && <Link to="/records" className="btn btn-link btn-sm p-0">View all ({history.length})<Icon name="arrow-right" /></Link>}</div>
          {!records.data && !records.error ? <LoadingState /> : !history.length ? <EmptyState icon="shield-check" title="No violations" message="" /> :
            <div className="table-responsive"><table className="table dash-table mb-0"><thead><tr><th>Date</th><th>Violation</th><th>Decision</th><th>Evidence</th></tr></thead><tbody>
              {history.slice(0, RECENT).map(record => <tr key={record.id}>
                <td className="text-nowrap">{when(record.reportedAt)}</td><td>{record.violationType || "Unspecified"}</td>
                <td>{decisionLabel(record.osa_decision, "Not recorded")}</td>
                <td><button className="btn btn-outline-primary btn-sm" onClick={() => setEvidence(record)}><Icon name="eye" />View</button></td>
              </tr>)}
            </tbody></table></div>}
        </div></section></div>
        <div className="col-xl-5"><section className="card h-100 dash-card"><div className="card-body">
          <div className="dash-card-head"><h2 className="mb-0">Recent entries</h2></div>
          {!entries.data && !entries.error ? <LoadingState /> : !entries.data?.results.length ? <EmptyState icon="upc-scan" title="No entries yet" message="" /> :
            <div className="table-responsive"><table className="table dash-table mb-0"><thead><tr><th>Time</th><th>Decision</th><th>Result</th></tr></thead><tbody>
              {entries.data.results.slice(0, RECENT).map(item => <tr key={item.id}>
                <td className="text-nowrap">{when(item.scan_time)}</td><td>{decisionLabel(item.osa_decision, "Not reviewed")}</td>
                <td>{OUTCOMES[item.outcome] || "Not recorded"}</td>
              </tr>)}
            </tbody></table></div>}
        </div></section></div>
      </div>
      {evidence && <ViolationEvidenceModal record={evidence} onClose={() => setEvidence(null)} />}
      {reporting && <ReportLostIdModal studentNumber={student.student_number} studentName={student.full_name} onClose={() => setReporting(false)} onReported={setReported} />}
      {editing && <StudentFormModal student={student} schools={roster.data?.map(item => item.college) || []} onClose={() => setEditing(false)} onSaved={onSaved} />}
    </>}
  </>;
}
