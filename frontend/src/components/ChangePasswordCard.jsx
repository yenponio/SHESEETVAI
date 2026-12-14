import { useId, useRef, useState } from "react";
import useLiveData from "../hooks/useLiveData";
import { ErrorState, Icon } from "./UI";
import { STUDENT_API, postJson } from "../api";
import { signedInEmail } from "../osaSession";

const ROLES = [["OSA", "OSA"], ["GUARD", "Guard"]];

// Reset the password of an OSA or guard account. Always confirmed with the signed-in
// OSA account's own password; the backend verifies it and stores only a hash.
export default function ChangePasswordCard() {
  const ids = { account: useId(), current: useId(), next: useId(), again: useId() };
  const email = signedInEmail();
  const accounts = useLiveData(`${STUDENT_API}osa/accounts/`);
  const [role, setRole] = useState("OSA");
  const [target, setTarget] = useState("");
  const [values, setValues] = useState({ current: "", next: "", again: "" });
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState("");
  const pending = useRef(false);
  const update = name => event => setValues(previous => ({ ...previous, [name]: event.target.value }));
  const type = visible ? "text" : "password";

  const list = (accounts.data?.accounts || []).filter(item => item.role === role);
  // Default choice: your own account for OSA, the first guard for Guard.
  const chosen = list.some(item => item.email === target) ? target
    : (list.find(item => item.email.toLowerCase() === (email || "").toLowerCase()) || list[0])?.email || "";
  const own = chosen.toLowerCase() === (email || "").toLowerCase();

  function pickRole(next) { setRole(next); setTarget(""); setError(null); setDone(""); }

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    if (!chosen) return setError({ field: "account", message: `There is no ${role === "OSA" ? "OSA" : "guard"} account yet.` });
    if (values.next.length < 8) return setError({ field: "next", message: "Use at least 8 characters for the new password." });
    if (values.next !== values.again) return setError({ field: "again", message: "The new passwords do not match." });
    pending.current = true; setBusy(true); setError(null); setDone("");
    try {
      const result = await postJson(`${STUDENT_API}osa/change-password/`, { email, target_email: chosen, current_password: values.current, new_password: values.next });
      setDone(result.message); setValues({ current: "", next: "", again: "" });
    } catch (failure) {
      const field = { current_password: "current", new_password: "next", target_email: "account" }[failure.field] || "";
      setError({ field, message: failure.message });
    } finally { pending.current = false; setBusy(false); }
  }
  const invalid = name => (error?.field === name ? "is-invalid" : "");

  return <section className="card"><div className="card-body">
    <div className="d-flex justify-content-between align-items-center gap-2 mb-2">
      <h2 className="mb-0"><Icon name="key" /> Reset password</h2>
      <div className="btn-group btn-group-sm role-toggle" role="group" aria-label="Account type">
        {ROLES.map(([value, label]) => <button key={value} type="button" className={`btn ${role === value ? "btn-primary" : "btn-outline-primary"}`} aria-pressed={role === value} onClick={() => pickRole(value)}>{label}</button>)}
      </div>
    </div>
    <form onSubmit={submit} noValidate><div className="row g-2">
      <div className="col-md-3"><label className="form-label" htmlFor={ids.account}>{role === "OSA" ? "OSA account" : "Guard account"}</label>
        <select id={ids.account} className={`form-select ${invalid("account")}`} value={chosen} onChange={event => { setTarget(event.target.value); setDone(""); }} disabled={!list.length}>
          {!list.length && <option value="">{accounts.data ? "No accounts" : "Loading..."}</option>}
          {list.map(item => <option key={item.email} value={item.email}>{item.email}{item.email.toLowerCase() === (email || "").toLowerCase() ? " (you)" : ""}</option>)}
        </select></div>
      <div className="col-md-3"><label className="form-label" htmlFor={ids.current}>{own ? "Current password" : "Your password"}</label>
        <input id={ids.current} type={type} className={`form-control ${invalid("current")}`} autoComplete="current-password" value={values.current} onChange={update("current")} /></div>
      <div className="col-md-3"><label className="form-label" htmlFor={ids.next}>New password</label>
        <input id={ids.next} type={type} className={`form-control ${invalid("next")}`} autoComplete="new-password" value={values.next} onChange={update("next")} /></div>
      <div className="col-md-3"><label className="form-label" htmlFor={ids.again}>Repeat new password</label>
        <input id={ids.again} type={type} className={`form-control ${invalid("again")}`} autoComplete="new-password" value={values.again} onChange={update("again")} /></div>
    </div>
    <ErrorState error={error?.message} />
    {done && <div className="alert sh-alert mt-2 mb-0" role="status"><Icon name="check2-circle" /> {done}</div>}
    <div className="d-flex align-items-center gap-3 mt-2">
      <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !email || !chosen || !values.current || !values.next || !values.again}>{busy ? <><span className="spinner-border spinner-border-sm" />Saving...</> : <><Icon name="check2" />{own ? "Change password" : "Reset password"}</>}</button>
      <div className="form-check mb-0"><input id="show-new-passwords" type="checkbox" className="form-check-input" checked={visible} onChange={event => setVisible(event.target.checked)} />
        <label className="form-check-label small" htmlFor="show-new-passwords">Show passwords</label></div>
    </div>
    </form>
  </div></section>;
}
