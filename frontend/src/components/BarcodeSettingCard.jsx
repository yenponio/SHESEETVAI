import { useId, useRef, useState } from "react";
import useLiveData from "../hooks/useLiveData";
import Modal from "./Modal";
import { StatusBadge, ErrorState, LoadingState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";

// Persistent ON/OFF switch for student ID barcodes, stored in the backend SystemSetting row.
export default function BarcodeSettingCard() {
  const switchId = useId(), helpId = useId();
  const setting = useLiveData(`${STUDENT_API}settings/barcode/`);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const pending = useRef(false);
  // Prefer the most recent server state: a successful save, or a newer poll.
  const latest = [saved, setting.data].filter(Boolean).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0];
  const enabled = latest?.barcode_enabled;

  async function save(value) {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError("");
    try {
      setSaved(await postJson(`${STUDENT_API}settings/barcode/`, { barcode_enabled: value }));
      setConfirming(false);
    } catch (failure) {
      setError(failure.message);
    } finally {
      pending.current = false; setBusy(false);
    }
  }
  function toggle() {
    if (enabled) { setError(""); setConfirming(true); } else save(true);
  }

  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="upc-scan" /> Student ID barcode</h2>
    {!latest && !setting.error ? <LoadingState message="Loading barcode setting..." /> : !latest ? <ErrorState error={setting.error} /> : <>
      <StatusBadge icon={enabled ? "check-circle" : "slash-circle"} strong={!enabled}>{enabled ? "Enabled" : "Disabled"}</StatusBadge>
      <div className="form-check form-switch barcode-switch mt-3">
        <input className="form-check-input" type="checkbox" role="switch" id={switchId} aria-describedby={helpId} checked={Boolean(enabled)} disabled={busy} onChange={toggle} />
        <label className="form-check-label fw-semibold" htmlFor={switchId}>Allow Student ID Barcode {busy && <span className="spinner-border spinner-border-sm ms-1" aria-label="Saving" />}</label>
      </div>
      <p id={helpId} className="small mt-2 mb-0">{enabled
        ? "ON: student ID barcodes are shown in student records and the kiosk accepts barcode scans."
        : "OFF: barcode numbers are hidden in student records and the kiosk rejects barcode scans. No gate cycle starts from a rejected scan."}</p>
      <p className="small text-muted mt-2 mb-0">Saved in the database; it stays the same after a refresh or restart. Student records, profiles, dress-code detection and the gate itself are not otherwise affected.</p>
      <ErrorState error={!confirming ? error : ""} />
      {setting.error && <p className="small text-muted mt-2 mb-0">{setting.error}</p>}
    </>}
    {confirming && <Modal id="disable-barcode-modal" title="Disable student ID barcodes?" busy={busy} onClose={() => setConfirming(false)} footer={<>
      <button className="btn btn-outline-primary" disabled={busy} onClick={() => setConfirming(false)}>Cancel</button>
      <button className="btn btn-primary" disabled={busy} onClick={() => save(false)}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="slash-circle" />Disable barcodes</>}</button>
    </>}><p className="fw-semibold">Students will not be able to scan their ID barcode at the kiosk.</p><p>Barcode numbers will also be hidden on the Students and profile pages. You can turn this back on at any time.</p><div className="alert sh-alert mb-0"><Icon name="info-circle" /> Stored barcodes are not deleted.</div><ErrorState error={error} /></Modal>}
  </div></section>;
}
