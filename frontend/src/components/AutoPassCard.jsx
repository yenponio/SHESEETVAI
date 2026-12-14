import { useId, useRef, useState } from "react";
import useLiveData from "../hooks/useLiveData";
import { StatusBadge, ErrorState, LoadingState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";

// When the AI passes a student, the gate opens without waiting for OSA.
export default function AutoPassCard() {
  const switchId = useId(), helpId = useId();
  const setting = useLiveData(`${STUDENT_API}settings/auto-pass/`);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const latest = [saved, setting.data].filter(Boolean).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0];
  const on = latest?.auto_open_on_pass;

  async function save(value) {
    if (pending.current) return;
    pending.current = true; setBusy(true); setError("");
    try { setSaved(await postJson(`${STUDENT_API}settings/auto-pass/`, { auto_open_on_pass: value })); }
    catch (failure) { setError(failure.message); }
    finally { pending.current = false; setBusy(false); }
  }

  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="door-open" /> Automatic entry</h2>
    {!latest && !setting.error ? <LoadingState message="Loading..." /> : !latest ? <ErrorState error={setting.error} /> : <>
      <StatusBadge icon={on ? "check-circle" : "person-check"} strong={!on}>{on ? "On" : "Off - OSA checks every scan"}</StatusBadge>
      <div className="form-check form-switch barcode-switch mt-3">
        <input className="form-check-input" type="checkbox" role="switch" id={switchId} aria-describedby={helpId} checked={Boolean(on)} disabled={busy} onChange={() => save(!on)} />
        <label className="form-check-label fw-semibold" htmlFor={switchId}>Open gate when the AI passes {busy && <span className="spinner-border spinner-border-sm ms-1" aria-label="Saving" />}</label>
      </div>
      <p id={helpId} className="small mt-2 mb-0">{on
        ? "ON: students who pass go straight in. Only violations go to OSA."
        : "OFF: OSA confirms every scan, including passes."}</p>
      <ErrorState error={error} />
    </>}
  </div></section>;
}
