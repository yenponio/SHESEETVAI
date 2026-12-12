import { Link } from "react-router-dom";
import { gateMessage } from "../../hooks/useGateCycle";

function Row({ label, state, text, help }) {
  return <div className="status-row"><div><span className="fw-semibold">{label}</span>{help && <div className="small text-muted">{help}</div>}</div>
    <span className={`state-pill state-${state}`}><span className="state-light" aria-hidden="true" />{text}</span></div>;
}

// Only statuses the system can actually detect; anything else is reported as such.
export default function GateStatusCard({ system, camera }) {
  const s = system.data;
  const arduino = system.error ? ["unknown", "Unknown"] : !s ? ["unknown", "Checking..."] : s.arduino_connected ? ["ok", "Connected"] : ["bad", "Disconnected"];
  const gate = system.error || !s ? ["unknown", system.error ? "Unknown" : "Checking..."] : s.gate_ready ? ["ok", "Ready"] : ["bad", "Offline"];
  const cam = camera.error ? ["bad", "Unavailable"] : !camera.data ? ["unknown", "Checking..."] : camera.data.active ? ["ok", "Active"] : ["idle", "Idle"];
  const barcode = !s ? ["unknown", "Checking..."] : s.barcode_enabled ? ["ok", "Enabled"] : ["bad", "Disabled"];
  return <section className="card flex-grow-1"><div className="card-body">
    <h2 className="mb-3">Gate system status</h2>
    <div className="d-grid gap-1">
      <Row label="Arduino Uno (USB bridge)" state={arduino[0]} text={arduino[1]} />
      <Row label="Gate" state={gate[0]} text={gate[1]} help={s?.active_cycle ? gateMessage(s.active_cycle) : s ? "No active gate attempt." : ""} />
      <Row label="Camera service" state={cam[0]} text={cam[1]} help={camera.data && !camera.data.active ? "Starts after a valid ID scan." : ""} />
      <Row label="Barcode scanning" state={barcode[0]} text={barcode[1]} help="System Settings switch" />
      <Row label="Barcode scanner device" state="unknown" text="Not detectable" help="USB scanners act as keyboards" />
      <Row label="SMTP email" state={!s ? "unknown" : s.smtp_configured ? "ok" : "idle"} text={!s ? "Checking..." : s.smtp_configured ? "Configured" : "Not configured"} />
    </div>
    <p className="small text-muted mt-3 mb-0">Physical gate position is estimated by the firmware; the time of last gate communication is not recorded. <Link to="/settings">Details</Link></p>
  </div></section>;
}
