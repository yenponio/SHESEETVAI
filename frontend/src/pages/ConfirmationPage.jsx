import { useRef, useState } from "react";

import useLiveData from "../hooks/useLiveData";
import useGateCycle, { gateMessage } from "../hooks/useGateCycle";
import ConfirmDecisionModal from "../components/ConfirmDecisionModal";
import EvidenceImage from "../components/EvidenceImage";
import { PageHeading, StatusBadge, ErrorState, EmptyState, LoadingState, Icon } from "../components/UI";
const API = "http://127.0.0.1:8000/api/students/";
const OSA_DECISION_KEY = "sheseetv_osa_decision";
export default function ConfirmationPage() {
  const pending = useLiveData(`${API}ai-inspection/pending/`, 0, 1000);
  const roster = useLiveData(API);
  const camera = useLiveData("http://127.0.0.1:5000/camera-status");
  const [selection, setSelection] = useState(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const inFlight = useRef(false);
  const candidate = pending.data?.success ? pending.data.inspection : null;
  const inspection = candidate?.id === result?.inspectionId ? null : candidate;
  const currentGate = useGateCycle(inspection?.attempt_id);
  const resultGate = useGateCycle(result?.attemptId);
  const offline = currentGate.cycle?.connected === false;
  const expired = selection && selection.inspection.id !== inspection?.id;
  const blocked = expired || (offline && selection?.decision !== "DENY");
  const student = roster.data?.find(item => item.student_number === inspection?.student.student_number);
  const [remarks, setRemarks] = useState("");
  function choose(decision) { if (!processing && inspection) { setError(""); setSelection({ decision, inspection }); } }
  async function submit() {
    if (inFlight.current || !selection || blocked) return;
    inFlight.current = true;
    setProcessing(true);
    setError("");
    const { decision, inspection: review } = selection;
    try {
      const response = await fetch(`${API}ai-inspection/review/`, { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({inspection_id:review.id, decision, remarks, reviewer_email:localStorage.getItem("osaEmail") || ""}) });
      const data = await response.json();
      if (!response.ok || !data.success) throw new Error(data.message || "Unable to submit this decision.");
      localStorage.setItem(OSA_DECISION_KEY, JSON.stringify({student_number:review.student.student_number, decision, inspection_id:review.id, attempt_id:review.attempt_id, timestamp:Date.now()}));
      setResult({ decision, inspectionId:review.id, attemptId:review.attempt_id, name:review.student.name, message:data.message });
      setSelection(null); setRemarks("");
    } catch (issue) { setError(issue.message || "Cannot connect to the server. No opening has been confirmed."); }
    finally { inFlight.current = false; setProcessing(false); }
  }
  // Decision buttons are always shown; they stay disabled until a student is waiting.
  const actions = <div className="decision-actions" aria-label="OSA decisions"><button id="btn-confirm-allow" className="btn btn-soft w-100" disabled={!inspection || processing || offline} onClick={() => choose("YES")}><Icon name="door-open" />Confirm Violation and Allow Entry</button>
          <button id="btn-no-violation" className="btn btn-outline-primary w-100" disabled={!inspection || processing || offline} onClick={() => choose("NO")}><Icon name="check2-circle" />No Violation</button>
          <button id="btn-confirm-deny" className="btn btn-primary w-100" disabled={!inspection || processing} onClick={() => choose("DENY")}><Icon name="shield-x" />Confirm Violation and Deny Entry</button></div>;
  return <><PageHeading title="Live Detection" description="Review each inspection and make a decision." />
    <ErrorState error={pending.error} />
    {offline && <div role="alert" className="alert alert-warning">The gate is offline. Entry can't be allowed until the gate is started. Deny still works.</div>}
    {result && <section className="alert sh-alert" role="status" id="review-result-toast"><div className="d-flex align-items-center gap-2 mb-1"><Icon name={result.decision === "DENY" ? "shield-x" : "check2-circle"} /><strong>{result.decision === "DENY" ? "ENTRY DENIED" : result.decision === "NO" ? "No violation confirmed" : "Confirm-and-allow decision submitted"}</strong></div><div className="small">{result.name} | {result.message}</div>
      <div className="small mt-1">{result.decision === "DENY" ? "Gate remains closed. No official offense recorded." : resultGate.error || (resultGate.cycle ? gateMessage(resultGate.cycle) : "Waiting for gate acknowledgement. Entry has not been confirmed.")}</div></section>}
    <div className="row g-4 align-items-start"><div className="col-lg-7 col-xl-8"><section className="card"><div className="card-body"><div className="d-flex justify-content-between align-items-center gap-2 mb-3"><h2 className="mb-0">Captured evidence</h2><StatusBadge icon="camera-video">{camera.error ? "Camera off" : camera.data ? camera.data.active ? "Camera active" : "Camera idle" : "Checking camera"}</StatusBadge></div>
      {inspection ? <EvidenceImage id="captured-student-image" src={inspection.screenshot} alt={`Inspection evidence for ${inspection.student.name}`} /> : <div className="media-frame">{!pending.data && !pending.error ? <LoadingState message="Checking for inspections..." /> : <EmptyState icon="camera" title="Ready for the next inspection" message="Scan a student ID to start." />}</div>}
      <div className="media-caption"><span><Icon name="image" /> {inspection ? `Inspection #${inspection.id}` : "Evidence"}</span><span>{inspection ? new Date(inspection.detected_at).toLocaleString("en-PH", {timeZone:"Asia/Manila"}) : ""}</span></div>
      <div className="review-status-row"><div><span className="section-label">Status</span><p className="mb-0 small">{inspection ? "Waiting for your decision" : "Waiting for inspection"}</p></div><div id="entrance-sensor-status"><span className="section-label">Gate</span><p className="mb-0 small">{currentGate.cycle ? currentGate.cycle.outcome.replaceAll("_", " ") : "No one at the gate"}</p></div></div>
    </div></section></div>
    <div className="col-lg-5 col-xl-4 guard-side">
      <section className="card guard-student"><div className="card-body">
        <div className="d-flex justify-content-between align-items-center gap-2 mb-2"><h2 className="mb-0">Student</h2><StatusBadge icon="person-check">{inspection ? "Awaiting decision" : "No pending review"}</StatusBadge></div>
        <div className="guard-id">
          <div className="guard-photo">{inspection?.student.photo ? <img src={inspection.student.photo} alt={`ID of ${inspection.student.name}`} /> : <Icon name="person" />}</div>
          {inspection ? <div className="min-w-0">
            <h3>{inspection.student.name}</h3>
            <p className="guard-id-number">{inspection.student.student_number}</p>
            <p className="guard-id-line">{inspection.student.college}</p>
            <p className="guard-id-line text-muted">{student?.email || "No email on file"}</p>
          </div> : <div className="min-w-0"><h3>No student awaiting review</h3><p className="guard-id-line text-muted">Details appear here when a student is scanned.</p></div>}
        </div>
      </div></section>
      <div className="guard-boxes">
        <div className="guard-box"><span>Minor violations</span><strong>{inspection ? student?.offense_counts?.total_minor_offenses ?? "-" : "-"}</strong></div>
        <div className="guard-box"><span>Major offenses</span><strong>{inspection ? student?.offense_counts?.equivalent_major_offenses ?? "-" : "-"}</strong></div>
        <div className={`guard-box ${inspection?.ai_result === "VIOLATION" ? "guard-box-alert" : inspection ? "guard-box-ok" : ""}`}><span>AI result</span><strong>{inspection ? (inspection.ai_result === "VIOLATION" ? "Violation" : inspection.ai_result === "PASS" ? "Passed" : inspection.ai_result) : "-"}</strong></div>
      </div>
      <section className="card guard-findings"><div className="card-body">
        <h2 className="mb-2">Detected</h2>
        {inspection?.excused_violations?.length > 0 && <div className="alert sh-alert small py-2 mb-2"><Icon name="cloud-rain" /> Rainy Day Mode: excused {inspection.excused_violations.join(", ")}.</div>}
        {!inspection ? <p className="small text-muted mb-0">Nothing to review.</p> : inspection.violations.length ? <ul className="mb-0 ps-3">{inspection.violations.map((item,index) => <li key={`${item}-${index}`}>{item}</li>)}</ul> : <p className="mb-0">No violation detected. Please confirm.</p>}
        {inspection && <p className="small text-muted mb-0 mt-2" id="gate-status" role="status">{currentGate.error || gateMessage(currentGate.cycle)}</p>}
      </div></section>
      <section className="card decision-card"><div className="card-body">
        <div className="d-flex justify-content-between align-items-center gap-2 mb-2"><h2 className="mb-0">Decision</h2>{!inspection && <span className="small text-muted">Turns on when a student is scanned</span>}</div>
        {actions}
      </div></section>
    </div>
    </div>
    {selection && <ConfirmDecisionModal remarks={remarks} setRemarks={setRemarks} selection={selection} busy={processing} blocked={blocked} error={expired ? "This inspection was already handled. Close this window." : blocked ? "The gate is offline. Decision not saved. The gate must be started first." : error} onClose={() => setSelection(null)} onSubmit={submit} />}
  </>;
}
