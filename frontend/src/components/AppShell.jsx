import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { setViewingPeriod, useViewingPeriod } from "../academicPeriod";
import Sidebar from "./Sidebar";
import { navigation } from "../navigation";
import Topbar from "./Topbar";
import Modal from "./Modal";
// Remember the collapsed sidebar across page changes and refreshes (per browser).
const STORAGE_KEY = "osaSidebarCompact";
function readCompact() { try { return localStorage.getItem(STORAGE_KEY) === "1"; } catch { return false; } }

export default function AppShell({ children }) {
  const [compact, setCompactState] = useState(readCompact);
  function setCompact(value) {
    setCompactState(value);
    try { localStorage.setItem(STORAGE_KEY, value ? "1" : "0"); } catch { /* storage unavailable: keep in memory only */ }
  }
  const [mobile, setMobile] = useState(false);
  const { pathname } = useLocation();
  const viewing = useViewingPeriod();
  const title = navigation.find(([path]) => pathname.startsWith(path))?.[2] || "OSA workspace";
  return <div className={`app-shell ${compact ? "is-compact" : ""}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside id="desktop-navigation" className="desktop-sidebar"><Sidebar compact={compact} onToggleCompact={() => setCompact(!compact)} /></aside>
    <div className="workspace"><Topbar title={title} compact={compact} toggleDesktop={() => setCompact(!compact)} openMobile={() => setMobile(true)} />
      <main id="main-content" key={viewing?.id ?? "current"} className="container-fluid app-content" tabIndex={-1}>
        {viewing && <div className="alert sh-alert archived-period-banner d-flex flex-wrap align-items-center justify-content-between gap-2" role="status">
          <span><i className="bi bi-archive" aria-hidden="true" /> Viewing archived records: <strong>{viewing.label}</strong>. Read-only history; new scans and live reviews always go to the current semester.</span>
          <span className="d-flex flex-wrap gap-2"><Link className="btn btn-outline-primary btn-sm" to="/academic-periods">Academic periods</Link>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setViewingPeriod(null)}>Return to current semester</button></span>
        </div>}
        {children}</main></div>
    {mobile && <Modal drawer title="Navigation" id="mobile-navigation" onClose={() => setMobile(false)}><Sidebar onNavigate={() => setMobile(false)} /></Modal>}
  </div>;
}
