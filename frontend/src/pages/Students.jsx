import { useRef, useState } from "react";
import { postJson, STUDENT_API } from "../api";
import { Link } from "react-router-dom";
import useLiveData from "../hooks/useLiveData";
import StudentFormModal from "../components/StudentFormModal";
import Modal from "../components/Modal";
import AdminPasswordField from "../components/AdminPasswordField";
import { signedInEmail } from "../osaSession";
import { SeverityLegend } from "../components/Severity";
import { MAJOR_THRESHOLD, studentSeverity } from "../severity";
const minors = item => item.offense_counts?.total_minor_offenses ?? 0;
const HISTORY_FILTERS = {
  recorded: item => minors(item) > 0, none: item => minors(item) === 0,
  minor: item => minors(item) > 0 && minors(item) < MAJOR_THRESHOLD, major: item => minors(item) >= MAJOR_THRESHOLD,
};
import { PageHeading, SearchBar, Pagination, LoadingState, EmptyState, ErrorState, StatusBadge, Icon } from "../components/UI";
export default function Students() {
  const { data, error, updatedAt } = useLiveData(STUDENT_API);
  const [search, setSearch] = useState("");
  const [school, setSchool] = useState("");
  const [offenses, setOffenses] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState(null);   // { student: null } = add, { student } = edit
  const [saved, setSaved] = useState({});   // id -> { row, at }, shown until the next poll catches up
  const [notice, setNotice] = useState("");
  const fresh = Array.isArray(data) ? data : [];
  const newer = id => saved[id] && (!updatedAt || saved[id].at > updatedAt);
  const students = [...fresh.map(item => newer(item.id) ? saved[item.id].row : item),
    ...Object.values(saved).filter(entry => newer(entry.row.id) && !fresh.some(item => item.id === entry.row.id)).map(entry => entry.row)].filter(item => !item.archived_at);
  const [removing, setRemoving] = useState(null);
  function removeStudent(item) { setNotice(""); setRemoving(item); }
  function onRemoved(item) {
    setRemoving(null);
    setSaved(previous => ({ ...previous, [item.id]: { row: { ...item, archived_at: true }, at: Date.now() } }));
    setNotice(`${item.full_name} was removed from the roster. Their barcode no longer works; violation, gate and inspection history is kept.`);
  }
  const filtered = students.filter(item => [item.student_number,item.full_name,item.email,item.barcode,item.student_status,item.course,item.year_level].some(value => String(value || "").toLowerCase().includes(search.toLowerCase())) && (!school || item.college === school) && (!offenses || HISTORY_FILTERS[offenses](item)));
  const pages = Math.max(1,Math.ceil(filtered.length / 10));
  const current = Math.min(page,pages);
  function onSaved(row, added) {
    setSaved(previous => ({ ...previous, [row.id]: { row, at: new Date() } }));
    setNotice(`${row.full_name} (${row.student_number}) was ${added ? "added" : "updated"}.`);
    if (added) { setSearch(row.student_number); setSchool(""); setOffenses(""); setPage(1); }
  }
  return <><PageHeading title="Students" description="Registered student identities and backend-derived official offense totals."><div className="d-flex flex-wrap align-items-center gap-2"><span className="status-badge"><Icon name="people" />{data ? `${students.length} registered` : "Loading roster"}</span><button className="btn btn-primary" onClick={() => { setNotice(""); setForm({ student: null }); }}><Icon name="person-plus" />Add student</button></div></PageHeading>
    <ErrorState error={error} />{notice && <div className="alert sh-alert d-flex justify-content-between align-items-center gap-2" role="status"><span><Icon name="check-circle" /> {notice}</span><button type="button" className="btn-close" aria-label="Dismiss" onClick={() => setNotice("")} /></div>}
    <section className="card"><div className="card-body"><div className="row g-3 mb-4"><div className="col-md-6"><SearchBar label="Search students" placeholder={students.some(item => item.barcode_hidden) ? "Name, student ID or email" : "Name, student ID, barcode or email"} value={search} onChange={value => {setSearch(value);setPage(1);}} /></div>
    <div className="col-sm-6 col-md-3"><label className="form-label" htmlFor="student-school-filter">School</label><select id="student-school-filter" className="form-select" value={school} onChange={event => {setSchool(event.target.value);setPage(1);}}><option value="">All schools</option>{[...new Set(students.map(item => item.college))].sort().map(value => <option key={value}>{value}</option>)}</select></div>
    <div className="col-sm-6 col-md-3"><label className="form-label" htmlFor="student-offense-filter">Official history</label><select id="student-offense-filter" className="form-select" value={offenses} onChange={event => {setOffenses(event.target.value);setPage(1);}}><option value="">All students</option><option value="recorded">With official offenses</option><option value="none">No official offenses (green)</option><option value="minor">1-2 minor (yellow)</option><option value="major">3+ major threshold (red)</option></select></div></div>
    <SeverityLegend className="mb-3" />
    {!data && !error ? <LoadingState /> : <><div className="table-responsive"><table className="table"><thead><tr><th>Student ID / Barcode</th><th>Name / School</th><th>Email</th><th>Status</th><th>Minor offenses</th><th>Major equivalent</th><th>Actions</th></tr></thead><tbody>{filtered.slice((current-1)*10,current*10).map(item => <tr key={item.id} className={`sev-row sev-row-${studentSeverity(minors(item)).level}`} title={`${studentSeverity(minors(item)).label}: ${minors(item)} official minor ${minors(item) === 1 ? "violation" : "violations"}`}><td className="text-nowrap"><strong>{item.student_number}</strong><div className="small text-muted">{item.barcode_hidden ? "Barcode hidden (disabled)" : item.barcode || "No barcode"}</div></td><td><div className="name-with-dot">{item.profile_picture && <img src={item.profile_picture} alt="" className="rounded-circle" width="36" height="36" style={{objectFit:"cover"}} />}<div><strong>{item.full_name}</strong><div className="small text-muted">{item.college}</div>{item.lost_id && <div className="mt-1"><StatusBadge icon="slash-circle" strong>ID lost - blocked</StatusBadge></div>}</div></div></td><td>{item.email || "No email recorded"}</td><td>{item.student_status || "Not recorded"}</td><td>{item.offense_counts?.total_minor_offenses ?? "Not available"}</td><td>{item.offense_counts?.equivalent_major_offenses ?? "Not available"}</td><td className="text-nowrap"><div className="btn-group btn-group-sm student-actions" role="group" aria-label={`Actions for ${item.full_name}`}><Link className="btn btn-outline-primary" to={`/students/${encodeURIComponent(item.student_number)}`} title="View profile" aria-label={`View profile of ${item.full_name}`}><Icon name="person-vcard" />View</Link><button type="button" className="btn btn-outline-primary" onClick={() => { setNotice(""); setForm({ student: item }); }} title="Edit information" aria-label={`Edit information of ${item.full_name}`}><Icon name="pencil-square" />Edit</button><button type="button" className="btn btn-outline-danger" onClick={() => removeStudent(item)} aria-label={`Delete ${item.full_name} from roster`}>Delete</button></div></td></tr>)}</tbody></table></div>{!filtered.length && <EmptyState title={error ? "Student data unavailable" : students.length ? "No students match" : "No students registered"} message={students.length ? "Try a different search or school filter." : "Use Add student to register the first student."} />}<Pagination page={current} pages={pages} total={filtered.length} onChange={setPage} /></>}
    </div></section><p className="small text-muted mt-3">Students can be added and their information edited here. Delete removes a student from the roster and disables scans. Scan, entry and offense history stay linked.</p>
    {removing && <RemoveStudentModal student={removing} onClose={() => setRemoving(null)} onRemoved={onRemoved} />}
    {form && <StudentFormModal student={form.student} schools={students.map(item => item.college)} onClose={() => setForm(null)} onSaved={row => onSaved(row, !form.student)} />}</>;
}

// Removal is a soft delete (archived_at): history stays linked, scans stop.
// Authorized with the signed-in OSA account password, verified by the backend.
function RemoveStudentModal({ student, onClose, onRemoved }) {
  const [email, setEmail] = useState(signedInEmail);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const pending = useRef(false);
  async function confirm(event) {
    event?.preventDefault();
    if (pending.current || !password) return;
    pending.current = true; setBusy(true); setError(null);
    try {
      await postJson(`${STUDENT_API}${student.id}/archive/`, { email: (email || signedInEmail()).trim(), password, confirm: true });
      onRemoved(student);
    } catch (failure) {
      setError({ message: failure.message, field: failure.field }); setPassword("");
    } finally { pending.current = false; setBusy(false); }
  }
  return <Modal id="remove-student-modal" title="Confirm Student Deletion" busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-outline-danger period-delete-confirm" disabled={busy || !password} onClick={confirm}>{busy ? <><span className="spinner-border spinner-border-sm" />Removing...</> : <><Icon name="trash" />Confirm Deletion</>}</button>
  </>}><form onSubmit={confirm} noValidate>
    <p>Are you sure you want to remove <strong>{student.full_name}</strong> ({student.student_number}) from the student roster?</p>
    <p className="small text-muted">Their barcode stops working at the gate. Previous violations, gate transactions, AI inspections and reports are kept. To authorize this action, please enter your administrator account password.</p>
    <AdminPasswordField email={email} setEmail={setEmail} password={password} setPassword={setPassword} invalid={error?.field === "password"} autoFocus />
    <ErrorState error={error?.message} />
  </form></Modal>;
}
