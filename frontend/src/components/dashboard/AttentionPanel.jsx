import { Link } from "react-router-dom";
import useLiveData from "../../hooks/useLiveData";
import { STUDENT_API } from "../../api";
import { Icon, LoadingState } from "../UI";

const ICONS = {
  pending_reviews: "hourglass-split", major_threshold: "exclamation-octagon", failed_emails: "envelope-exclamation",
  stuck_emails: "envelope-arrow-up", lost_ids: "person-badge", gate_offline: "door-closed", camera_offline: "camera-video-off",
  semester_ending: "calendar-event", no_semester: "calendar-x",
};

// What OSA should act on first, for the current semester. Counts come from the
// backend (attention.py); the camera item uses the dashboard's own camera check.
export default function AttentionPanel({ camera, refreshKey = 0 }) {
  const { data, error } = useLiveData(`${STUDENT_API}attention/`, refreshKey);
  const items = [...(data?.items || [])];
  if (camera?.error) {
    items.push({ key: "camera_offline", level: "high", title: "Camera is not running",
      detail: "Dress-code checks can't run. Start the camera service.",
      link: "/settings", action: "System status" });
    items.sort((a, b) => ["high", "medium", "info"].indexOf(a.level) - ["high", "medium", "info"].indexOf(b.level));
  }
  const urgent = items.filter(item => item.level === "high").length;

  return <section className="card attention-panel mb-4" aria-labelledby="attention-title"><div className="card-body">
    <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
      <h2 id="attention-title" className="mb-0"><Icon name="bell" /> Needs attention</h2>
      {data && <span className={`attention-total ${urgent ? "attention-total-urgent" : ""}`}>{items.length ? `${items.length} item${items.length === 1 ? "" : "s"}${urgent ? ` | ${urgent} urgent` : ""}` : "All clear"}</span>}
    </div>
    {!data && !error ? <LoadingState message="Checking what needs attention..." /> :
      error && !data ? <div className="attention-item attention-high" role="alert"><Icon name="wifi-off" className="attention-icon" />
        <div className="attention-body"><strong>Cannot reach the SHESEETVAI server</strong><span>Start the system, then refresh this page.</span></div></div> :
      !items.length ? <div className="attention-clear"><Icon name="check2-circle" /> Nothing needs action right now.</div> :
      <ul className="attention-list">{items.map(item => <li key={item.key} className={`attention-item attention-${item.level}`}>
        <Icon name={ICONS[item.key] || "info-circle"} className="attention-icon" />
        <div className="attention-body">
          <strong>{item.title}{item.count != null && <span className="attention-count">{item.count}</span>}</strong>
          <span>{item.detail}</span>
        </div>
        <Link className="btn btn-outline-primary btn-sm text-nowrap" to={item.link}>{item.action}<Icon name="arrow-right" /></Link>
      </li>)}</ul>}
  </div></section>;
}
