import { Navigate, useNavigate } from "react-router-dom";
import { isSignedIn, signOut } from "../osaSession";
import LiveClock from "./dashboard/LiveClock";
import { Icon } from "./UI";

// The guard's screen: only the gate review page, no OSA workspace.
export default function GuardRoute({ children }) {
  const navigate = useNavigate();
  if (!isSignedIn()) return <Navigate to="/osa" replace />;
  function logout() { signOut(); navigate("/osa"); }
  return <div className="guard-shell">
    <header className="guard-header">
      <div className="d-flex align-items-center gap-3">
        <span className="brand-mark"><Icon name="shield-check" /></span>
        <div><strong className="guard-title">SHESEETVAI</strong><div className="small text-muted">Gate review</div></div>
      </div>
      <div className="d-flex align-items-center gap-3">
        <LiveClock />
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={logout}><Icon name="box-arrow-right" />Log out</button>
      </div>
    </header>
    <main className="container-fluid guard-content">{children}</main>
  </div>;
}
