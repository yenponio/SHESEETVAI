import { useId, useRef, useState } from "react";
import Modal from "./Modal";
import { ErrorState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";

// Records a lost ID against an existing student. studentNumber pre-fills and locks the field.
export default function ReportLostIdModal({ studentNumber = "", studentName = "", onClose, onReported }) {
  const numberId = useId(), notesId = useId();
  const [number, setNumber] = useState(studentNumber);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  async function submit(event) {
    event?.preventDefault();
    if (pending.current) return;
    if (!number.trim()) { setError("Enter the student ID number."); return; }
    pending.current = true; setBusy(true); setError("");
    try {
      const data = await postJson(`${STUDENT_API}lost-ids/`, { student_number: number.trim(), notes: notes.trim() });
      onReported?.(data.report);
      onClose();
    } catch (failure) {
      setError(failure.message);
    } finally {
      pending.current = false; setBusy(false);
    }
  }
  return <Modal id="report-lost-id-modal" title="Report lost student ID" busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-primary" disabled={busy} onClick={submit}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="exclamation-triangle" />Report as lost</>}</button>
  </>}><form onSubmit={submit}>
    {studentName && <p className="fw-semibold">{studentName} | {studentNumber}</p>}
    {!studentNumber && <div className="mb-3"><label className="form-label" htmlFor={numberId}>Student ID number</label><input id={numberId} className="form-control" value={number} onChange={event => setNumber(event.target.value)} placeholder="e.g. 20951987" autoComplete="off" required /></div>}
    <div className="mb-3"><label className="form-label" htmlFor={notesId}>Notes (optional)</label><textarea id={notesId} className="form-control" rows={2} maxLength={200} value={notes} onChange={event => setNotes(event.target.value)} placeholder="Where or when the ID was lost" /></div>
    <div className="alert sh-alert mb-0"><Icon name="slash-circle" /> The ID will be <strong>blocked immediately</strong>: scanning it at the kiosk is rejected and the gate stays closed. The block is lifted when the report is marked found or replaced on the Lost IDs page.</div>
    <ErrorState error={error} /></form></Modal>;
}
