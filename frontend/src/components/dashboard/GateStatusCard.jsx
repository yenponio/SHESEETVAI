import { gateMessage } from "../../hooks/useGateCycle";

function Row({ label, state, text, help }) {
  return <div className="status-row"><div><span className="fw-semibold">{label}</span>{help && <div className="small text-muted">{help}</div>}</div>
    <span className={`state-pill state-${state}`}><span className="state-light" aria-hidden="true" />{text}</span></div>;
}

// Only statuses the system can actually detect; anything else is reported as such.
export default function GateStatusCard({ system, camera, title = "System status" }) {
  const s = system.data;
  const arduino = system.error ? ["unknown", "Unknown"] : !s ? ["unknown", "Checking..."] : s.arduino_connected ? ["ok", "Connected"] : ["bad", "Disconnected"];
  const gate = system.error || !s ? ["unknown", system.error ? "Unknown" : "Checking..."] : s.gate_ready ? ["ok", "Ready"] : ["bad", "Offline"];
  const cam = camera.error ? ["bad", "Unavailable"] : !camera.data ? ["unknown", "Checking..."] : camera.data.active ? ["ok", "Active"] : ["idle", "Idle"];
  const barcode = !s ? ["unknown", "Checking..."] : s.barcode_enabled ? ["ok", "Enabled"] : ["bad", "Disabled"];
  return <section className="card flex-grow-1"><div className="card-body">
    <h2 className="mb-3">{title}</h2>
    <div className="d-grid gap-1">
      <Row label="Arduino Uno" state={arduino[0]} text={arduino[1]} />
      <Row label="Gate" state={gate[0]} text={gate[1]} help={s?.active_cycle ? gateMessage(s.active_cycle) : ""} />
      <Row label="Camera service" state={cam[0]} text={cam[1]}  />
      <Row label="ID scanning" state={barcode[0]} text={barcode[1]} />
      <Row label="Rainy Day Mode" state={!s ? "unknown" : s.rainy_mode ? "ok" : "idle"} text={!s ? "Checking..." : s.rainy_mode ? "On today" : "Off"} />
      <Row label="Email sending" state={!s ? "unknown" : s.smtp_configured ? "ok" : "idle"} text={!s ? "Checking..." : s.smtp_configured ? "Set up" : "Not set up"} />
    </div>
  </div></section>;
}
