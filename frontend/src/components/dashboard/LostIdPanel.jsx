import { useEffect, useId, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import Modal from "../Modal";
import ReportLostIdModal from "../ReportLostIdModal";
import { StatusBadge, EmptyState, LoadingState, ErrorState, Pagination, Icon } from "../UI";
import { STUDENT_API, postJson } from "../../api";

const STATUS = {
  LOST: { label: "Lost - ID blocked", icon: "slash-circle", strong: true },
  REPLACED: { label: "Replaced", icon: "arrow-repeat" },
  RESOLVED: { label: "Resolved (found)", icon: "check2-circle" },
};
const ACTIONS = {
  REPLACED: ["Mark ID as replaced", "A new student ID card has been issued. The block is lifted.", "If the replacement card has a new barcode, update the student's barcode in the admin site so the old card stops working."],
  RESOLVED: ["Mark ID as found", "The original student ID card has been recovered. The block is lifted.", "The student can scan the same card again immediately."],
};
const manila = value => new Date(value).toLocaleString("en-PH", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" });

export default function LostIdPanel() {
  const filterId = useId();
  const [filter, setFilter] = useState("LOST");
  const [page, setPage] = useState(1);
  const [overrides, setOverrides] = useState({});
  const [reporting, setReporting] = useState(false);
  const [closing, setClosing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const pending = useRef(false);
  const { hash } = useLocation();
  useEffect(() => { if (hash === "#lost-ids") document.getElementById("lost-ids")?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [hash]);
  const { data, error } = useLiveData(`${STUDENT_API}lost-ids/?page=${page}${filter ? `&status=${filter}` : ""}`);
  // Show a just-saved change immediately; the next poll returns the same backend state.
  const fetched = data?.results || [];
  const unseen = page === 1 ? Object.values(overrides).filter(row => !fetched.some(item => item.id === row.id)).sort((a, b) => b.id - a.id) : [];
  const rows = [...unseen, ...fetched.map(row => overrides[row.id] || row)].filter(row => !filter || row.status === filter);
  const remember = report => setOverrides(previous => ({ ...previous, [report.id]: report }));

  async function closeReport() {
    if (pending.current) return;
    pending.current = true; setBusy(true); setActionError("");
    try {
      const result = await postJson(`${STUDENT_API}lost-ids/${closing.row.id}/status/`, { status: closing.status });
      remember(result.report);
      setClosing(null);
    } catch (failure) {
      setActionError(failure.message);
    } finally {
      pending.current = false; setBusy(false);
    }
  }

  return <section className="card mb-4" id="lost-ids"><div className="card-body">
    <div className="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-3">
      <div><h2 className="mb-1">Lost student IDs</h2><p className="small text-muted mb-0">Students whose ID cards were reported lost. A lost ID is blocked at the scanner until it is marked found or replaced.</p></div>
      <div className="d-flex flex-wrap align-items-center gap-2">
        {data?.counts && <StatusBadge icon="exclamation-triangle" strong={data.counts.LOST > 0}>{data.counts.LOST} open</StatusBadge>}
        <button className="btn btn-primary btn-sm" onClick={() => setReporting(true)}><Icon name="plus-circle" />Report lost ID</button>
      </div>
    </div>
    <div className="row g-3 mb-3"><div className="col-sm-6 col-md-4"><label className="form-label" htmlFor={filterId}>Status</label>
      <select id={filterId} className="form-select" value={filter} onChange={event => { setFilter(event.target.value); setPage(1); }}>
        <option value="LOST">Lost (open)</option><option value="REPLACED">Replaced</option><option value="RESOLVED">Resolved (found)</option><option value="">All reports</option>
      </select></div></div>
    <ErrorState error={error} />
    {!data && !error ? <LoadingState message="Loading lost ID reports..." /> : <>
      <div className="table-responsive"><table className="table"><thead><tr><th>Student ID</th><th>Student / School</th><th>Reported lost (Manila)</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        {rows.map(row => { const status = STATUS[row.status] || { label: row.status_label, icon: "info-circle" }; return <tr key={row.id}>
          <td className="text-nowrap"><strong>{row.student_number}</strong></td>
          <td><strong>{row.name}</strong><div className="small text-muted">{row.college}</div>{row.notes && <div className="small text-muted fst-italic">{row.notes}</div>}</td>
          <td className="text-nowrap">{manila(row.reported_at)}{row.resolved_at && <div className="small text-muted">Closed {manila(row.resolved_at)}</div>}</td>
          <td><StatusBadge icon={status.icon} strong={status.strong}>{status.label}</StatusBadge></td>
          <td><div className="d-flex flex-wrap gap-2">
            <Link className="btn btn-outline-primary btn-sm text-nowrap" to={`/students/${encodeURIComponent(row.student_number)}`} aria-label={`View profile of ${row.name}`}><Icon name="person-vcard" />Profile</Link>
            {row.status === "LOST" && <><button className="btn btn-outline-primary btn-sm text-nowrap" onClick={() => { setActionError(""); setClosing({ row, status: "REPLACED" }); }}><Icon name="arrow-repeat" />Replaced</button>
              <button className="btn btn-outline-primary btn-sm text-nowrap" onClick={() => { setActionError(""); setClosing({ row, status: "RESOLVED" }); }}><Icon name="check2-circle" />Found</button></>}
          </div></td>
        </tr>; })}
      </tbody></table></div>
      {data && !rows.length && <EmptyState icon="person-badge" title={filter === "LOST" ? "No open lost ID reports" : "No lost ID reports"} message={filter === "LOST" ? "Reported lost IDs will appear here." : "Try a different status filter."} />}
      {data && data.pages > 1 && <Pagination page={data.page} pages={data.pages} total={data.total} onChange={setPage} />}
    </>}
    {reporting && <ReportLostIdModal onClose={() => setReporting(false)} onReported={report => { remember(report); setFilter("LOST"); setPage(1); }} />}
    {closing && <Modal id="close-lost-id-modal" title={ACTIONS[closing.status][0]} busy={busy} onClose={() => setClosing(null)} footer={<>
      <button className="btn btn-outline-primary" disabled={busy} onClick={() => setClosing(null)}>Cancel</button>
      <button className="btn btn-primary" disabled={busy} onClick={closeReport}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="check2" />Confirm</>}</button>
    </>}><p className="fw-semibold">{closing.row.name} | {closing.row.student_number}</p><p>{ACTIONS[closing.status][1]}</p><div className="alert sh-alert mb-0"><Icon name="info-circle" /> {ACTIONS[closing.status][2]}</div><ErrorState error={actionError} /></Modal>}
  </div></section>;
}
