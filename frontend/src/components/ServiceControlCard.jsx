import { useId, useRef, useState } from "react";
import useLiveData from "../hooks/useLiveData";
import Modal from "./Modal";
import { ErrorState, Icon, StatusBadge } from "./UI";
import { STUDENT_API, postJson } from "../api";

const SERVICES_API = `${STUDENT_API}services/`;

// Gate start: choose the USB port and tick the two safety checks (no password).
function StartGateModal({ ports, busy, error, onClose, onStart }) {
  const ids = { port: useId(), closed: useId(), monitor: useId() };
  const arduinos = ports.filter(port => port.arduino);
  const [port, setPort] = useState(arduinos.length === 1 ? arduinos[0].device : "");
  const [closed, setClosed] = useState(false);
  const [monitor, setMonitor] = useState(false);
  const chosen = ports.find(item => item.device === port);
  const ready = port && closed && monitor;
  const missing = [!port && "choose the USB port", !(closed && monitor) && "tick both safety checks"].filter(Boolean);
  const start = event => { event?.preventDefault(); if (ready) onStart({ port, motors_closed: true, serial_monitor_closed: true }); };
  return <Modal id="start-gate-modal" title="Start the gate" busy={busy} onClose={onClose} footer={<>
    <button className="btn btn-outline-primary" disabled={busy} onClick={onClose}>Cancel</button>
    <button className="btn btn-primary" disabled={busy || !ready} onClick={start}>{busy ? <><span className="spinner-border spinner-border-sm" />Starting...</> : <><Icon name="play-circle" />Start gate</>}</button>
  </>}><form onSubmit={start} noValidate>
    <label className="form-label" htmlFor={ids.port}>Gate USB port</label>
    <select id={ids.port} className={`form-select ${error?.field === "port" ? "is-invalid" : ""}`} value={port} onChange={event => setPort(event.target.value)}>
      <option value="">{ports.length ? "Choose the port" : "No USB ports found"}</option>
      {ports.map(item => <option key={item.device} value={item.device}>{item.device} - {item.description}{item.arduino ? " (Arduino)" : ""}</option>)}
    </select>
    {!arduinos.length && <div className="form-text">No Arduino found. Plug in the gate by USB, then reopen this window.</div>}
    {chosen && !chosen.arduino && <div className="form-text text-danger">This port does not look like the Arduino.</div>}
    <div className={`border rounded p-2 mt-3 ${error?.field === "safety" ? "border-danger" : ""}`}>
      <p className="small fw-semibold mb-2"><Icon name="exclamation-triangle" /> Safety checks</p>
      <div className="form-check"><input id={ids.closed} type="checkbox" className="form-check-input" checked={closed} onChange={event => setClosed(event.target.checked)} />
        <label className="form-check-label small" htmlFor={ids.closed}>The gate motors are in the CLOSED position.</label></div>
      <div className="form-check"><input id={ids.monitor} type="checkbox" className="form-check-input" checked={monitor} onChange={event => setMonitor(event.target.checked)} />
        <label className="form-check-label small" htmlFor={ids.monitor}>Arduino Serial Monitor is closed.</label></div>
    </div>
    {missing.length > 0 && <p className="small text-muted mt-2 mb-0">To start: {missing.join(" and ")}.</p>}
    <ErrorState error={error?.message} />
  </form></Modal>;
}

// System Settings: start the gate (port + safety checks) and the email sender (one click).
export default function ServiceControlCard() {
  const [refreshKey, setRefreshKey] = useState(0);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [gateDialog, setGateDialog] = useState(false);
  const [gateError, setGateError] = useState(null);
  const pending = useRef(false);
  const { data, error: loadError } = useLiveData(SERVICES_API, refreshKey, 4000);
  const gate = data?.gate; const mail = data?.email;

  async function start(what, body = {}) {
    if (pending.current) return;
    pending.current = true; setBusy(what); setNotice(""); setError(""); setGateError(null);
    try {
      const result = await postJson(`${SERVICES_API}${what}/start/`, body);
      setNotice(result.message); setGateDialog(false); setRefreshKey(key => key + 1);
    } catch (failure) {
      if (what === "gate") setGateError({ message: failure.message, field: failure.field }); else setError(failure.message);
    } finally { pending.current = false; setBusy(""); }
  }

  const gateState = !gate ? "Checking..." : gate.running ? (gate.ready ? "Running" : "Starting") : "Not running";
  const spinner = <span className="spinner-border spinner-border-sm" aria-hidden="true" />;
  return <section className="card h-100"><div className="card-body">
    <h2><Icon name="play-circle" /> Start gate and email</h2>
    <p className="small text-muted">Each opens in its own window. Close the window to stop it.</p>
    <ErrorState error={loadError && !data ? "Cannot reach the SHESEETVAI server." : ""} />
    {data && data.local === false ? <div className="alert sh-alert mb-0"><Icon name="info-circle" /> {data.message}</div> : <>
      {notice && <div className="alert sh-alert" role="status"><Icon name="check2-circle" /> {notice}</div>}
      <ErrorState error={error} />
      <div className="service-row">
        <div><span className="fw-semibold"><Icon name="door-open" /> Gate (Arduino)</span>
          <div className="small text-muted">{gate ? (gate.ports.some(port => port.arduino) ? "Arduino connected" : "Arduino not connected") : ""}</div>
</div>
        <StatusBadge icon={gate?.running ? "check2-circle" : "slash-circle"} strong={gate && !gate.running}>{gateState}</StatusBadge>
        <button className="btn btn-primary btn-sm text-nowrap" disabled={!gate || gate.running || Boolean(busy)} onClick={() => { setNotice(""); setGateError(null); setGateDialog(true); }}><Icon name="play-fill" />Start gate</button>
      </div>
      <div className="service-row">
        <div><span className="fw-semibold"><Icon name="envelope" /> Email sender</span><div className="small text-muted">{mail ? (mail.smtp_configured ? "Ready to send" : "Email not set up") : ""}</div></div>
        <StatusBadge icon={mail?.running ? "check2-circle" : "slash-circle"} strong={mail && !mail.running}>{!mail ? "Checking..." : mail.running ? "Running" : "Not running"}</StatusBadge>
        <button className="btn btn-primary btn-sm text-nowrap" disabled={!mail || mail.running || Boolean(busy)} onClick={() => start("email")}>{busy === "email" ? <>{spinner}Starting...</> : <><Icon name="play-fill" />Start email</>}</button>
      </div>
    </>}
    {gateDialog && <StartGateModal ports={gate?.ports || []} busy={busy === "gate"} error={gateError} onClose={() => setGateDialog(false)} onStart={body => start("gate", body)} />}
  </div></section>;
}
