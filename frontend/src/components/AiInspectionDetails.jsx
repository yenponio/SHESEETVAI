import { useEffect, useState } from "react";
import { Icon } from "./UI";

const LIVE_URL = "http://127.0.0.1:5000/inspection-live";
const PARTS = [["shoulders", "Shoulders"], ["hips", "Hips"], ["knees", "Knees"], ["ankles", "Ankles"]];

function Check({ ok, label, okText = "Visible", badText = "Not visible" }) {
  return <span className={`ai-check ${ok ? "ai-ok" : "ai-bad"}`}><span className={`sev-dot sev-${ok ? "green" : "red"}`} aria-hidden="true" />{label}<span className="visually-hidden">: {ok ? okText : badText}</span></span>;
}

// Live AI inspection messages that used to be drawn on the camera image.
// Display only: polls the camera service while a scan is active.
export default function AiInspectionDetails({ attemptId }) {
  const [live, setLive] = useState(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!attemptId) return undefined;
    let disposed = false, timer, controller;
    async function poll() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 3000);
      try {
        const response = await fetch(LIVE_URL, { cache: "no-store", signal: controller.signal });
        const data = await response.json();
        if (!disposed && String(data.attempt_id) === String(attemptId)) { setLive(data); setError(false); }
      } catch {
        if (!disposed) setError(true);
      } finally {
        clearTimeout(timeout);
        if (!disposed) timer = setTimeout(poll, 700);
      }
    }
    poll();
    return () => { disposed = true; clearTimeout(timer); controller?.abort(); };
  }, [attemptId]);

  const current = attemptId && String(live?.attempt_id) === String(attemptId) ? live : null;
  const finished = current?.state === "FINISHED";
  const frames = current?.frame_results;
  return <div className="ai-details">
    <span className="section-label">AI inspection details</span>
    {!attemptId ? <p className="small text-muted mb-0">Scan an ID to start the inspection.</p>
      : error && !current ? <p className="small mb-0"><Icon name="exclamation-circle" /> AI camera service unavailable.</p>
      : !current ? <p className="small text-muted mb-0">Starting camera...</p> : <>
        <p className={`ai-message mb-2 ${finished ? "" : current.student_detected && current.full_body ? "ai-msg-ok" : "ai-msg-warn"}`} aria-live="polite">
          <Icon name={finished ? "clipboard-check" : current.student_detected ? "person-check" : "person-x"} />{current.message || "Waiting for student"}
          {current.countdown !== null && current.countdown !== undefined && !finished && current.state === "WAITING" && <span className="text-muted"> ({current.countdown.toFixed(1)}s)</span>}
        </p>
        {current.hint && <div className="ai-hint mb-2"><Icon name="info-circle" />{current.hint}</div>}

        <div className="ai-row"><span className="ai-row-label">Student detected</span><Check ok={current.student_detected} label={current.student_detected ? "Yes" : "No"} okText="Detected" badText="Not detected" /></div>
        {current.checks && <div className="ai-row"><span className="ai-row-label">Body visibility</span><div className="ai-checks">{PARTS.map(([key, label]) => <Check key={key} ok={current.checks[key]} label={label} />)}</div></div>}
        {current.checks && <div className="ai-row"><span className="ai-row-label">Full body</span><Check ok={current.full_body} label={current.full_body ? "Shoulders to ankles visible" : "Shoulders to ankles required"} okText="OK" badText="Required" /></div>}

        {current.parser_frame && <div className="ai-row"><span className="ai-row-label">Dress-code check</span><div className="flex-grow-1">
          <div className="d-flex justify-content-between small"><span>Frame {Math.min(current.parser_frame, current.parser_total)} of {current.parser_total}</span>{finished && <span className="text-muted">Majority vote</span>}</div>
          <div className="overview-bar mt-1" role="img" aria-label={`Frame ${current.parser_frame} of ${current.parser_total}`}><span className="sev-yellow" style={{ width: `${Math.min(100, current.parser_frame / current.parser_total * 100)}%` }} /></div>
        </div></div>}
        {frames && !finished && <div className="ai-row"><span className="ai-row-label">Latest frame</span><div className="ai-checks">
          <Check ok={frames.shoulders} label="Shoulders" okText="Covered" badText="Exposed" />
          <Check ok={frames.midriff} label={`Midriff (${frames.midriff_coverage}%)`} okText="Covered" badText="Exposed" />
          <Check ok={frames.knees} label="Knees" okText="Covered" badText="Exposed" />
        </div></div>}

        {finished && current.final && <div className={`ai-final ${current.final === "PASS" ? "ai-final-pass" : "ai-final-violation"}`}>
          <strong><Icon name={current.final === "PASS" ? "check-circle" : "exclamation-triangle"} />AI result: {current.final === "PASS" ? "Pass" : "Suspected violation"}</strong>
          {current.violations?.length ? <ul className="mb-0 ps-3 small">{current.violations.map(item => <li key={item}>{item}</li>)}</ul> : <p className="small mb-0">No violations detected.</p>}
          <p className="small text-muted mb-0 mt-1">Waiting for the OSA decision.</p>
        </div>}
      </>}
  </div>;
}
