import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import useLiveData from "../hooks/useLiveData";
import ViolationTable from "../components/ViolationTable";
import EvidenceImage from "../components/EvidenceImage";
import ReportLostIdModal from "../components/ReportLostIdModal";
import StudentFormModal from "../components/StudentFormModal";
import { PageHeading, Detail, ErrorState, EmptyState, LoadingState, StatusBadge, Icon } from "../components/UI";
const API = "http://127.0.0.1:8000/api/students/";
export default function StudentProfile() {
  const { studentNumber } = useParams();
  const navigate = useNavigate();
  const roster = useLiveData(API);
  const records = useLiveData(`${API}records/`);
  const entries = useLiveData(`${API}audit/?student_number=${encodeURIComponent(studentNumber)}`);
  const [editing, setEditing] = useState(false);
  const [saved, setSaved] = useState(null);   // { row, at }: just-saved info shown until the roster poll catches up
  const fresh = roster.data?.find(item => item.student_number === studentNumber);
  const student = saved?.row.student_number === studentNumber && (!fresh || !roster.updatedAt || saved.at > roster.updatedAt) ? saved.row : fresh;
  function onSaved(row) {
    setSaved({ row, at: new Date() });
    if (row.student_number !== studentNumber) navigate(`/students/${encodeURIComponent(row.student_number)}`, { replace: true });
  }
  const history = records.data?.records.filter(item => item.studentNumber === studentNumber) || [];
  const [reporting, setReporting] = useState(false);
  const [reported, setReported] = useState(null);
  // A just-filed report shows immediately; the roster poll confirms it within seconds.
  const lostId = student?.lost_id || (reported?.student_number === studentNumber ? reported : null);
  return <><PageHeading title={student?.full_name || "Student profile"} description="Identity, campus activity and official offense history."><div className="d-flex flex-wrap gap-2"><Link to="/students" className="btn btn-outline-primary"><Icon name="arrow-left" />Students</Link>{student && <button className="btn btn-primary" onClick={() => setEditing(true)}><Icon name="pencil-square" />Edit info</button>}</div></PageHeading><ErrorState error={roster.error || records.error || entries.error} />
    {!roster.data && !roster.error ? <LoadingState /> : !student ? <EmptyState title="Student not found" /> : <><div className="row g-4 mb-4"><div className="col-lg-7"><div className="card h-100"><div className="card-body"><h2>Identity & contact information</h2><div className="student-review-heading mt-3">{student.profile_picture && <img src={student.profile_picture} alt="Profile" />}{student.id_front && <img src={student.id_front} alt={`ID of ${student.full_name}`} />}<div><h3>{student.full_name}</h3><span className="text-muted small">{student.student_number}</span></div></div><dl className="detail-list"><Detail label="Student ID">{student.student_number}</Detail><Detail label="Barcode">{student.barcode_hidden ? "Hidden (student ID barcodes are disabled)" : student.barcode || "Not recorded"}</Detail><Detail label="School">{student.college}</Detail><Detail label="Course / Program">{student.course || "Not recorded"}</Detail>
      <Detail label="Year level">{student.year_level || "Not recorded"}</Detail>
      <Detail label="Status">{student.student_status || "Not recorded"}</Detail>
      <Detail label="Date registered">{student.date_registered || "Not recorded"}</Detail>
      <Detail label="Email">{student.email || "Not recorded"}</Detail>
        <Detail label="ID card status">{lostId ? <StatusBadge icon="slash-circle" strong>Lost - ID blocked since {new Date(lostId.reported_at).toLocaleDateString("en-PH", { timeZone:"Asia/Manila", dateStyle:"medium" })}</StatusBadge> : "No open lost ID report"}</Detail></dl>
        <div className="d-flex flex-wrap gap-2 mt-3">{lostId ? <Link className="btn btn-outline-primary btn-sm" to="/lost-ids"><Icon name="person-badge" />Manage in Lost IDs</Link> : <button className="btn btn-outline-primary btn-sm" onClick={() => setReporting(true)}><Icon name="exclamation-triangle" />Report lost ID</button>}</div></div></div></div>
      <div className="col-lg-5"><div className="card h-100"><div className="card-body"><h2>Offense & entry summary</h2><dl className="detail-list mt-4"><Detail label="Current minor offenses">{student.offense_counts?.total_minor_offenses}</Detail><Detail label="Equivalent major offenses">{student.offense_counts?.equivalent_major_offenses}</Detail><Detail label="Recorded scans">{entries.data?.total}</Detail><Detail label="Sensor-confirmed entries">{entries.data?.entered_total}</Detail></dl><p className="small text-muted mt-3 mb-0">Minor history is retained. Denied entry and rejected detections do not add official offenses.</p></div></div></div></div>
      <div className="row g-4 mb-4"><div className="col-lg-5"><section className="card h-100"><div className="card-body"><h2>Most recent official evidence</h2><EvidenceImage src={history[0]?.evidence_image} alt={`Evidence for ${student.full_name}'s most recent official report`} /><p className="small text-muted mt-2 mb-0">{history[0] ? `${history[0].date} ? ${history[0].violationType}` : "No official evidence report."}</p></div></section></div>
      <div className="col-lg-7"><section className="card h-100"><div className="card-body"><h2>Recent entry activity</h2><div className="table-responsive"><table className="table"><thead><tr><th>Scan (Manila)</th><th>OSA decision</th><th>Entry outcome</th></tr></thead><tbody>{entries.data?.results.slice(0,5).map(item => <tr key={item.id}><td>{new Date(item.scan_time).toLocaleString("en-PH",{timeZone:"Asia/Manila"})}</td><td>{item.osa_decision?.replaceAll("_"," ") || "Not reviewed"}</td><td>{item.outcome?.replaceAll("_"," ") || "Not recorded"}</td></tr>)}</tbody></table></div>{entries.data && !entries.data.results.length && <EmptyState title="No entry activity" />}</div></section></div></div>
      <section className="card"><div className="card-body"><h2>Official violation history</h2><ViolationTable records={history} loading={!records.data && !records.error} error={records.error} /></div></section>
      {reporting && <ReportLostIdModal studentNumber={student.student_number} studentName={student.full_name} onClose={() => setReporting(false)} onReported={setReported} />}
      {editing && <StudentFormModal student={student} schools={roster.data?.map(item => item.college) || []} onClose={() => setEditing(false)} onSaved={onSaved} />}</>}
  </>;
}
