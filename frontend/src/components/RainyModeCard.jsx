import { useId, useRef, useState } from "react";
import useLiveData from "../hooks/useLiveData";
import Modal from "./Modal";
import { StatusBadge, ErrorState, LoadingState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";

// Rainy Day Mode: footwear ("Slippers detected") is excused for today only.
// Stored in the backend; it switches itself off at midnight.
export default function RainyModeCard() {
  const switchId = useId(), helpId = useId();
  const setting = useLiveData(`${STUDENT_API}settings/rainy/`);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const pending = useRef(false);
  const latest = [saved, setting.data].filter(Boolean).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0];
  const on = latest?.rainy_mode;

  async function save(value) {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError("");
    try { setSaved(await postJson(`${STUDENT_API}settings/rainy/`, { rainy_mode: value })); setConfirming(false); }
    catch (failure) { setError(failure.message); }
    finally { pending.current = false; setBusy(false); }
  }

  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="cloud-rain" /> Rainy Day Mode</h2>
    {!latest && !setting.error ? <LoadingState message="Loading rainy day setting..." /> : !latest ? <ErrorState error={setting.error} /> : <>
      <StatusBadge icon={on ? "cloud-rain-heavy" : "sun"} strong={on}>{on ? "On for today" : "Off"}</StatusBadge>
      <div className="form-check form-switch barcode-switch mt-3">
        <input className="form-check-input" type="checkbox" role="switch" id={switchId} aria-describedby={helpId} checked={Boolean(on)} disabled={busy}
          onChange={() => { setError(""); if (on) save(false); else setConfirming(true); }} />
        <label className="form-check-label fw-semibold" htmlFor={switchId}>Allow slippers today {busy && <span className="spinner-border spinner-border-sm ms-1" aria-label="Saving" />}</label>
      </div>
      <p id={helpId} className="small mt-2 mb-0">{on
        ? "ON: slippers are allowed today. Everything else is still checked."
        : "OFF: the full dress code applies."}</p>
      <p className="small text-muted mt-2 mb-0">Turns off by itself at midnight.</p>
      <ErrorState error={!confirming ? error : ""} />
    </>}
    {confirming && <Modal id="rainy-mode-modal" title="Turn on Rainy Day Mode?" busy={busy} onClose={() => setConfirming(false)} footer={<>
      <button className="btn btn-outline-primary" disabled={busy} onClick={() => setConfirming(false)}>Cancel</button>
      <button className="btn btn-primary" disabled={busy} onClick={() => save(true)}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="cloud-rain" />Turn on for today</>}</button>
    </>}><p className="fw-semibold">Slippers will not be counted as a dress-code violation for the rest of today.</p>
      <p>If the AI detects only slippers, the inspection counts as a pass. Other items (shoulders, midriff, knees) are still flagged as usual.</p>
      <div className="alert sh-alert mb-0"><Icon name="info-circle" /> It switches off by itself at midnight. You can turn it off earlier at any time.</div><ErrorState error={error} /></Modal>}
  </div></section>;
}
