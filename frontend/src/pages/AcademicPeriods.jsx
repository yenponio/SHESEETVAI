import { useId, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import useLiveData from "../hooks/useLiveData";
import Modal from "../components/Modal";
import { PageHeading, StatusBadge, EmptyState, LoadingState, ErrorState, Icon, Detail } from "../components/UI";
import { STUDENT_API, postJson } from "../api";
import { setViewingPeriod, useViewingPeriod } from "../academicPeriod";
import AdminPasswordField from "../components/AdminPasswordField";
import { signedInEmail } from "../osaSession";

const PERIODS_API = `${STUDENT_API}academic-periods/`;
const STATUS = {
  ACTIVE: { label: "Active", icon: "check2-circle", strong: true },
  UPCOMING: { label: "Upcoming", icon: "calendar-plus" },
  ARCHIVED: { label: "Archived", icon: "archive" },
};
const longDate = value => new Date(`${value}T00:00:00`).toLocaleDateString("en-PH", { month: "long", day: "numeric", year: "numeric" });
const range = period => `${longDate(period.start_date)} to ${longDate(period.end_date)}`;
const manila = value => new Date(value).toLocaleString("en-PH", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" });
const nextDay = value => { const day = new Date(`${value}T00:00:00`); day.setDate(day.getDate() + 1); return day.toLocaleDateString("en-CA"); };
const counts = period => period.counts ? `${period.counts.scans} scans | ${period.counts.violations} official violations` : "";

// Suggest the academic year that contains today (June starts a new year).
function suggestedYear() {
  const now = new Date();
  const first = now.getMonth() >= 5 ? now.getFullYear() : now.getFullYear() - 1;
  return `${first}-${first + 1}`;
}

function PeriodForm({ onCreated }) {
  const ids = { year: useId(), semester: useId(), start: useId(), end: useId() };
  const [values, setValues] = useState({ academic_year: suggestedYear(), semester: "FIRST", start_date: "", end_date: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const update = name => event => setValues(previous => ({ ...previous, [name]: event.target.value }));
  const invalid = name => (error?.field === name ? "is-invalid" : "");

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    // Check the obvious mistakes before asking the server; the server checks everything again.
    if (!values.start_date || !values.end_date) return setError({ field: values.start_date ? "end_date" : "start_date", message: "Choose both a start date and an end date." });
    if (values.end_date <= values.start_date) return setError({ field: "end_date", message: "The end date must be after the start date." });
    pending.current = true; setBusy(true); setError(null);
    try {
      const result = await postJson(PERIODS_API, values);
      onCreated(result.period);
      setValues(previous => ({ ...previous, start_date: "", end_date: "" }));
    } catch (failure) {
      setError({ message: failure.message, field: failure.field });
    } finally {
      pending.current = false; setBusy(false);
    }
  }

  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="calendar-plus" /> Set up a new academic period</h2>
    <p className="small text-muted">A new period starts as <strong>Upcoming</strong>. It does not change the current semester until you set it as active.</p>
    <form onSubmit={submit} noValidate><div className="row g-3">
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.year}>Academic year *</label>
        <input id={ids.year} className={`form-control ${invalid("academic_year")}`} value={values.academic_year} onChange={update("academic_year")} placeholder="2026-2027" maxLength={9} required /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.semester}>Semester *</label>
        <select id={ids.semester} className={`form-select ${invalid("semester")}`} value={values.semester} onChange={update("semester")}>
          <option value="FIRST">1st Semester</option><option value="SECOND">2nd Semester</option><option value="SUMMER">Summer</option></select></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.start}>Start date *</label>
        <input id={ids.start} type="date" className={`form-control ${invalid("start_date")}`} value={values.start_date} onChange={update("start_date")} required /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.end}>End date *</label>
        <input id={ids.end} type="date" className={`form-control ${invalid("end_date")}`} value={values.end_date} min={values.start_date || undefined} onChange={update("end_date")} required /></div>
    </div>
    <ErrorState error={error?.message} />
    <button type="submit" className="btn btn-primary mt-3" disabled={busy}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="plus-circle" />Add academic period</>}</button>
    </form>
  </div></section>;
}

function ActivateModal({ period, active, mode, onClose, onActivated }) {
  const schedule = mode === "schedule";
  const ids = { agree: useId() };
  const [email, setEmail] = useState(signedInEmail);
  const [password, setPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Manila" });
  const outsideDates = today < period.start_date || today > period.end_date;

  async function confirm(event) {
    event?.preventDefault();
    if (pending.current || !agree) return;
    pending.current = true; setBusy(true); setError(null);
    try {
      const result = await postJson(`${PERIODS_API}${period.id}/activate/`, { email: email.trim(), password, confirm: true, mode });
      onActivated(result);
    } catch (failure) {
      setError({ message: failure.message, field: failure.field });
      setPassword("");
    } finally {
      pending.current = false; setBusy(false);
    }
  }

  return <Modal id="activate-period-modal" title={schedule ? "Schedule the next semester" : "Set the active academic period"} busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-primary" disabled={busy || !agree || !password} onClick={confirm}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name={schedule ? "calendar-check" : "check2"} />{schedule ? "Schedule" : "Activate"} {period.semester_label}</>}</button>
  </>}><form onSubmit={confirm} noValidate>
    <p className="fw-semibold mb-2">{active ? <>{active.label} <Icon name="arrow-right" /> {period.label}</> : period.label}</p>
    <p className="small text-muted">{range(period)}</p>
    {schedule && <p className="small">{active
      ? <>Nothing changes today. The day after <strong>{active.label}</strong> ends ({longDate(active.end_date)}), the system switches automatically:</>
      : <>No semester is running, so the switch happens {period.start_date <= today ? "right away" : `on ${longDate(period.start_date)}`}:</>}</p>}
    <p className="mb-1">{schedule ? "At the switch:" : "When you continue:"}</p>
    <ul className="small">
      <li>{active ? <><strong>{active.label}</strong> becomes <strong>Archived</strong>. Its scans, inspections and violations stay saved and can still be viewed.</> : "Existing records dated within this period, and any made between semesters, are grouped under it. Older records stay viewable as earlier history."}</li>
      <li>New ID scans, AI inspections and official violations are recorded under <strong>{period.label}</strong>.</li>
      <li>Violation records, the dashboard, audit logs, email history and reports start fresh for this semester. Each student's minor-offense count (3 minor = 1 major) starts again from zero.</li>
      <li><strong>Nothing is deleted.</strong> Students, lost-ID reports and system settings are not affected.</li>
    </ul>
    {!schedule && outsideDates && <div className="alert sh-alert"><Icon name="exclamation-triangle" /> Today is outside this period's dates ({range(period)}). Make sure this is the semester you mean to activate.</div>}
    {period.status === "ARCHIVED" && <div className="alert sh-alert"><Icon name="exclamation-triangle" /> This period was active before. Reactivating it adds new records to it again.</div>}
    <AdminFields email={email} setEmail={setEmail} password={password} setPassword={setPassword} invalid={error?.field === "password"} autoFocus />
    <div className="form-check mt-3"><input id={ids.agree} type="checkbox" className="form-check-input" checked={agree} onChange={event => setAgree(event.target.checked)} />
      <label className="form-check-label small" htmlFor={ids.agree}>I understand that the current semester will be archived and a new semester will start{schedule ? " automatically" : ""}.</label></div>
    <ErrorState error={error?.message} />
  </form></Modal>;
}

// OSA password confirmation shared with student removal (components/AdminPasswordField.jsx).
function AdminFields(props) { return <AdminPasswordField {...props} />; }

function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const pending = useRef(false);
  async function run(task) {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError(null);
    try { await task(); } catch (failure) { setError({ message: failure.message, field: failure.field }); }
    finally { pending.current = false; setBusy(false); }
  }
  return { busy, error, run };
}

function PeriodDetailsModal({ period, today, viewing, onClose, onOpenRecords, onActivate, onSchedule, onUnschedule }) {
  const status = STATUS[period.status];
  const ended = period.end_date < today;
  const isViewing = viewing?.id === period.id || (period.is_active && !viewing);
  return <Modal id="period-details-modal" title={period.label} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" onClick={onClose}>Close</button>
    <button className="btn btn-primary" disabled={isViewing} onClick={onOpenRecords}><Icon name="journal-check" />{isViewing ? "Currently viewing" : period.is_active ? "Open current records" : "Open historical records"}</button>
  </>}>
    <div className="d-flex flex-wrap gap-1 mb-3"><StatusBadge icon={status.icon} strong={status.strong}>{status.label}</StatusBadge>{period.scheduled && <StatusBadge icon="calendar-check">Starts automatically</StatusBadge>}</div>
    <dl className="detail-list">
      <Detail label="Academic year">{period.academic_year.replace("-", "–")}</Detail>
      <Detail label="Semester">{period.semester_label}</Detail>
      <Detail label="Start date">{longDate(period.start_date)}</Detail>
      <Detail label="End date">{longDate(period.end_date)}</Detail>
      <Detail label="Activated">{period.activated_at ? manila(period.activated_at) : "Never"}</Detail>
      <Detail label="Archived">{period.archived_at ? manila(period.archived_at) : "No"}</Detail>
      <Detail label="ID scans">{period.counts?.scans}</Detail>
      <Detail label="AI inspections">{period.counts?.inspections}</Detail>
      <Detail label="Official violations">{period.counts?.violations}</Detail>
    </dl>
    {!period.is_active && !ended && <div className="border-top pt-3 mt-3">
      <p className="small fw-semibold mb-2">Semester actions</p>
      <div className="d-flex flex-wrap gap-2">
        <button className="btn btn-outline-primary btn-sm" onClick={onActivate}><Icon name="check2-circle" />Set as active</button>
        {period.status === "UPCOMING" && (period.scheduled
          ? <button className="btn btn-outline-primary btn-sm" onClick={onUnschedule}><Icon name="x-circle" />Cancel schedule</button>
          : <button className="btn btn-outline-primary btn-sm" onClick={onSchedule}><Icon name="calendar-check" />Schedule as next</button>)}
      </div>
    </div>}
  </Modal>;
}

function EditPeriodModal({ period, onClose, onSaved }) {
  const ids = { year: useId(), semester: useId(), start: useId(), end: useId() };
  const fields = period.edit_fields || [];
  const locked = name => !fields.includes(name);
  const [values, setValues] = useState({ academic_year: period.academic_year, semester: period.semester, start_date: period.start_date, end_date: period.end_date });
  const [email, setEmail] = useState(signedInEmail);
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const update = name => event => setValues(previous => ({ ...previous, [name]: event.target.value }));
  const invalid = name => (error?.field === name ? "is-invalid" : "");

  function save(event) {
    event?.preventDefault();
    run(async () => {
      const body = { ...values, ...(period.is_active ? { email: email.trim(), password, confirm: true } : {}) };
      const result = await postJson(`${PERIODS_API}${period.id}/edit/`, body);
      onSaved(result.period);
    });
  }

  return <Modal id="edit-period-modal" title="Edit academic period" busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-primary" disabled={busy || (period.is_active && !password)} onClick={save}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="check2" />Save changes</>}</button>
  </>}><form onSubmit={save} noValidate>
    <p className="fw-semibold mb-1">{period.label}</p>
    {locked("academic_year") && <p className="small text-muted">{period.is_active ? "This is the active semester, so only its end date can change." : "This period has records linked to it, so only its end date can change."} Records are never moved by an edit.</p>}
    <div className="row g-3">
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.year}>Academic year</label>
        <input id={ids.year} className={`form-control ${invalid("academic_year")}`} value={values.academic_year} onChange={update("academic_year")} maxLength={9} disabled={locked("academic_year")} /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.semester}>Semester</label>
        <select id={ids.semester} className={`form-select ${invalid("semester")}`} value={values.semester} onChange={update("semester")} disabled={locked("semester")}>
          <option value="FIRST">1st Semester</option><option value="SECOND">2nd Semester</option><option value="SUMMER">Summer</option></select></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.start}>Start date</label>
        <input id={ids.start} type="date" className={`form-control ${invalid("start_date")}`} value={values.start_date} onChange={update("start_date")} disabled={locked("start_date")} /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.end}>End date</label>
        <input id={ids.end} type="date" className={`form-control ${invalid("end_date")}`} value={values.end_date} min={values.start_date} onChange={update("end_date")} /></div>
    </div>
    {period.is_active && <><div className="alert sh-alert mt-3"><Icon name="info-circle" /> The end date decides when this semester is archived automatically. Enter your password to confirm.</div>
      <AdminFields email={email} setEmail={setEmail} password={password} setPassword={setPassword} invalid={error?.field === "password"} /></>}
    <ErrorState error={error?.message} />
  </form></Modal>;
}

function DeletePeriodModal({ period, onClose, onDeleted }) {
  const [email, setEmail] = useState(signedInEmail);
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const label = `${period.semester_label}, Academic Year ${period.academic_year.replace("-", "–")}`;
  function confirm(event) {
    event?.preventDefault();
    run(async () => {
      await postJson(`${PERIODS_API}${period.id}/delete/`, { email: email.trim(), password, confirm: true });
      onDeleted(period);
    });
  }
  return <Modal id="delete-period-modal" title="Delete Academic Period?" busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-outline-danger period-delete-confirm" disabled={busy || !password} onClick={confirm}>{busy ? <><span className="spinner-border spinner-border-sm" />Deleting...</> : <><Icon name="trash" />Delete Academic Period</>}</button>
  </>}><form onSubmit={confirm} noValidate>
    <p>Are you sure you want to delete <strong>{label}</strong>?</p>
    <p className="small text-muted">This action will remove the academic period configuration. This operation is only permitted because no historical records are associated with this period. Students and all other records are not affected.</p>
    <AdminFields email={email} setEmail={setEmail} password={password} setPassword={setPassword} invalid={error?.field === "password"} />
    <ErrorState error={error?.message} />
  </form></Modal>;
}

export default function AcademicPeriods() {
  const navigate = useNavigate();
  const viewing = useViewingPeriod();
  const [refreshKey, setRefreshKey] = useState(0);
  const [activating, setActivating] = useState(null);   // { period, mode }
  const [details, setDetails] = useState(null);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const { data, error } = useLiveData(PERIODS_API, refreshKey, 15000);
  const active = data?.active;
  const periods = data?.periods || [];
  const earlier = data?.unassigned;
  const scheduled = data?.scheduled;
  const gap = data?.between_semesters;

  async function unschedule(period) {
    setActionError("");
    try {
      await postJson(`${PERIODS_API}${period.id}/unschedule/`, {});
      setNotice(`${period.label} will no longer start automatically.`); setRefreshKey(key => key + 1);
    } catch (failure) { setActionError(failure.message); }
  }
  const hasEarlier = Boolean(earlier && (earlier.scans || earlier.violations || earlier.inspections));

  function view(period) {
    setViewingPeriod(period.is_active ? null : period);
    navigate("/records");
  }

  return <>
    <PageHeading title="Academic Period Management" description="Organize records by academic year and semester. Starting a new semester archives the previous one; no records are deleted." />
    <ErrorState error={error} />
    {notice && <div className="alert sh-alert" role="status"><Icon name="check2-circle" /> {notice}</div>}
    <ErrorState error={actionError} />
    {!data && !error ? <LoadingState message="Loading academic periods..." /> : data && <>
      <div className="row g-4 mb-4">
        <div className="col-lg-6"><section className="card h-100"><div className="card-body">
          <div className="d-flex justify-content-between align-items-start gap-2 mb-2"><h2 className="mb-0"><Icon name="calendar-check" /> Current academic period</h2>
            {active && <StatusBadge icon="check2-circle" strong>Active</StatusBadge>}</div>
          {active ? <>
            <p className="h4 mt-3 mb-1">{active.semester_label}</p>
            <p className="text-muted mb-3">Academic Year {active.academic_year.replace("-", "–")}</p>
            <dl className="detail-list">
              <Detail label="Start date">{longDate(active.start_date)}</Detail>
              <Detail label="End date">{longDate(active.end_date)}</Detail>
              <Detail label="Activated">{active.activated_at ? manila(active.activated_at) : null}</Detail>
              <Detail label="Records this semester">{counts(active)}</Detail>
            </dl>
            <div className="alert sh-alert mt-3 mb-0">{scheduled
              ? <><Icon name="calendar-check" /> Automatic transition: on {longDate(nextDay(active.end_date))} this semester is archived and <strong>{scheduled.label}</strong> starts with fresh records.</>
              : <><Icon name="exclamation-triangle" /> No next semester is scheduled. When this semester ends ({longDate(active.end_date)}) it is archived automatically and the system waits, between semesters, until you activate the next one. Open the next period with <strong>View</strong> below and choose <strong>Schedule as next</strong> to switch automatically.</>}</div>
          </> : gap ? <>
            <p className="h4 mt-3 mb-1">Between semesters</p>
            <p className="text-muted">The last semester ended and was archived{gap.since ? ` on ${manila(gap.since)}` : ""}. Current pages start fresh: {gap.scans} scans and {gap.violations} official violations since then. They join the next semester when you activate it.</p>
            {scheduled ? <div className="alert sh-alert mb-0"><Icon name="calendar-check" /> <strong>{scheduled.label}</strong> starts automatically on {longDate(scheduled.start_date)}.</div>
              : <div className="alert sh-alert mb-0"><Icon name="exclamation-triangle" /> Set up the next academic period and set it as active.</div>}
          </> : <EmptyState icon="calendar-x" title="No active academic period" message="Records are not grouped by semester yet, so every page shows all records. Add a period and set it as active to start organizing by semester." />}
        </div></section></div>
        <div className="col-lg-6"><PeriodForm onCreated={period => { setNotice(`${period.label} was added as Upcoming.`); setRefreshKey(key => key + 1); }} /></div>
      </div>

      <section className="card"><div className="card-body">
        <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
          <div><h2 className="mb-1"><Icon name="archive" /> Academic periods and history</h2>
            <p className="small text-muted mb-0"><strong>View</strong> shows a period's details, its records and semester actions. Archived records open read-only, with a banner while you view them.</p></div>
          {viewing && <button className="btn btn-outline-primary btn-sm" onClick={() => setViewingPeriod(null)}><Icon name="arrow-counterclockwise" />Return to current semester</button>}
        </div>
        {!periods.length && !hasEarlier ? <EmptyState icon="calendar3" title="No academic periods yet" message="Add the current semester above to begin." /> :
          <div className="table-responsive"><table className="table"><thead><tr><th>Academic year</th><th>Semester</th><th>Dates</th><th>Status</th><th>Records</th><th>Actions</th></tr></thead><tbody>
            {periods.map(period => { const status = STATUS[period.status]; const isViewing = viewing?.id === period.id || (period.is_active && !viewing); return <tr key={period.id}>
              <td className="text-nowrap"><strong>{period.academic_year.replace("-", "–")}</strong></td>
              <td>{period.semester_label}</td>
              <td className="small">{range(period)}{period.archived_at && <div className="text-muted">Archived {manila(period.archived_at)}</div>}</td>
              <td><div className="d-flex flex-wrap gap-1"><StatusBadge icon={status.icon} strong={status.strong}>{status.label}</StatusBadge>{period.scheduled && <StatusBadge icon="calendar-check">Starts automatically</StatusBadge>}</div></td>
              <td className="small">{counts(period)}</td>
              <td className="text-nowrap"><div className="btn-group btn-group-sm student-actions" role="group" aria-label={`Actions for ${period.label}`}>
                <button type="button" className="btn btn-outline-primary" onClick={() => setDetails(period)} title={isViewing ? "Currently viewing" : "View details and records"}><Icon name="eye" />View</button>
                <button type="button" className="btn btn-outline-primary" disabled={!period.editable} onClick={() => setEditing(period)} title={period.editable ? "Edit period details" : period.edit_blocked_reason}><Icon name="pencil-square" />Edit</button>
                <button type="button" className="btn btn-outline-danger" disabled={!period.deletable} onClick={() => setDeleting(period)} title={period.deletable ? "Delete this unused period" : period.delete_blocked_reason}>Delete</button>
              </div></td>
            </tr>; })}
            {hasEarlier && <tr>
              <td colSpan={2}><strong>Records before academic periods</strong></td>
              <td className="small text-muted">Created before semesters were set up and outside every period's dates</td>
              <td><StatusBadge icon="archive">Archived</StatusBadge></td>
              <td className="small">{earlier.scans} scans | {earlier.violations} official violations</td>
              <td className="text-nowrap"><div className="btn-group btn-group-sm student-actions"><button type="button" className="btn btn-outline-primary" disabled={viewing?.id === "none"} onClick={() => view({ id: "none", label: "Records before academic periods", is_active: false })}><Icon name="eye" />View</button></div></td>
            </tr>}
          </tbody></table></div>}
      </div></section>
    </>}
    {details && <PeriodDetailsModal period={details} today={data.today} viewing={viewing} onClose={() => setDetails(null)}
      onOpenRecords={() => { setDetails(null); view(details); }}
      onActivate={() => { setDetails(null); setActivating({ period: details, mode: "now" }); }}
      onSchedule={() => { setDetails(null); setActivating({ period: details, mode: "schedule" }); }}
      onUnschedule={() => { setDetails(null); unschedule(details); }} />}
    {editing && <EditPeriodModal period={editing} onClose={() => setEditing(null)} onSaved={period => {
      setEditing(null); setNotice(`${period.label} was updated.`); setRefreshKey(key => key + 1); }} />}
    {deleting && <DeletePeriodModal period={deleting} onClose={() => setDeleting(null)} onDeleted={period => {
      setDeleting(null); if (viewing?.id === period.id) setViewingPeriod(null);
      setNotice(`${period.label} was deleted. No records were affected.`); setRefreshKey(key => key + 1); }} />}
    {activating && <ActivateModal period={activating.period} mode={activating.mode} active={active} onClose={() => setActivating(null)} onActivated={result => {
      setActivating(null); setViewingPeriod(null);
      setNotice(result.scheduled
        ? (result.scheduled.is_active ? `${result.scheduled.label} started now and is the active academic period.` : `${result.scheduled.label} is scheduled to start automatically when the current semester ends.`)
        : `${result.active.label} is now the active academic period.${result.previous ? ` ${result.previous.label} was archived; its records are kept.` : ""}`);
      setRefreshKey(key => key + 1);
    }} />}
  </>;
}
