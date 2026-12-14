import { useId, useRef, useState } from "react";
import { ErrorState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";
import { signedInEmail } from "../osaSession";

// Change the signed-in OSA account password (verified and hashed by the backend).
export default function ChangePasswordCard() {
  const ids = { current: useId(), next: useId(), again: useId() };
  const [values, setValues] = useState({ current: "", next: "", again: "" });
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState("");
  const pending = useRef(false);
  const email = signedInEmail();
  const update = name => event => setValues(previous => ({ ...previous, [name]: event.target.value }));
  const type = visible ? "text" : "password";

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    if (values.next.length < 8) return setError({ field: "next", message: "Use at least 8 characters for the new password." });
    if (values.next !== values.again) return setError({ field: "again", message: "The new passwords do not match." });
    pending.current = true; setBusy(true); setError(null); setDone("");
    try {
      const result = await postJson(`${STUDENT_API}osa/change-password/`, { email, current_password: values.current, new_password: values.next });
      setDone(result.message); setValues({ current: "", next: "", again: "" });
    } catch (failure) {
      setError({ field: failure.field === "current_password" ? "current" : failure.field === "new_password" ? "next" : "", message: failure.message });
    } finally { pending.current = false; setBusy(false); }
  }
  const invalid = name => (error?.field === name ? "is-invalid" : "");

  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="key" /> Account password</h2>
    <p className="small text-muted">Signed in as <strong>{email || "unknown account"}</strong>.</p>
    <form onSubmit={submit} noValidate><div className="row g-2">
      <div className="col-12"><label className="form-label" htmlFor={ids.current}>Current password</label>
        <input id={ids.current} type={type} className={`form-control ${invalid("current")}`} autoComplete="current-password" value={values.current} onChange={update("current")} /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.next}>New password</label>
        <input id={ids.next} type={type} className={`form-control ${invalid("next")}`} autoComplete="new-password" value={values.next} onChange={update("next")} /></div>
      <div className="col-sm-6"><label className="form-label" htmlFor={ids.again}>Repeat new password</label>
        <input id={ids.again} type={type} className={`form-control ${invalid("again")}`} autoComplete="new-password" value={values.again} onChange={update("again")} /></div>
    </div>
    <div className="form-check mt-2"><input id="show-new-passwords" type="checkbox" className="form-check-input" checked={visible} onChange={event => setVisible(event.target.checked)} />
      <label className="form-check-label small" htmlFor="show-new-passwords">Show passwords</label></div>
    <ErrorState error={error?.message} />
    {done && <div className="alert sh-alert mt-2 mb-0" role="status"><Icon name="check2-circle" /> {done}</div>}
    <button type="submit" className="btn btn-primary btn-sm mt-3" disabled={busy || !email || !values.current || !values.next || !values.again}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="check2" />Change password</>}</button>
    </form>
  </div></section>;
}
