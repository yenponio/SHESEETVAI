import { useId, useState } from "react";
import { Icon } from "./UI";
import { signedInEmail } from "../osaSession";

// Password confirmation used by every protected action (student removal,
// academic period changes). Masked by default, with a show/hide toggle.
// The email box only appears if no account is remembered from login.
export default function AdminPasswordField({ email, setEmail, password, setPassword, invalid, autoFocus = false }) {
  const ids = { email: useId(), password: useId() };
  const [visible, setVisible] = useState(false);
  const remembered = signedInEmail();
  return <div className="admin-password">
    {remembered
      ? <p className="small text-muted mb-2">Signed in as <strong>{remembered}</strong></p>
      : <div className="mb-3"><label className="form-label" htmlFor={ids.email}>OSA email</label>
          <input id={ids.email} type="email" className="form-control" autoComplete="username" value={email} onChange={event => setEmail(event.target.value)} /></div>}
    <label className="form-label" htmlFor={ids.password}>Account password</label>
    <div className="input-group">
      <input id={ids.password} type={visible ? "text" : "password"} className={`form-control ${invalid ? "is-invalid" : ""}`}
        autoComplete="current-password" placeholder="Enter your account password" value={password}
        onChange={event => setPassword(event.target.value)} autoFocus={autoFocus} aria-invalid={invalid || undefined} />
      <button type="button" className="btn btn-outline-primary" onClick={() => setVisible(value => !value)}
        aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible} title={visible ? "Hide password" : "Show password"}>
        <Icon name={visible ? "eye-slash" : "eye"} /></button>
    </div>
  </div>;
}
