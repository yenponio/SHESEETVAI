import AppShell from "./AppShell";
import { Navigate } from "react-router-dom";
import { isSignedIn, signedInRole } from "../osaSession";

// OSA workspace pages. Guards are sent to their own gate review screen.
function ProtectedRoute({ children }) {
  if (!isSignedIn()) return <Navigate to="/osa" replace />;
  if (signedInRole() === "GUARD") return <Navigate to="/guard" replace />;
  return <AppShell>{children}</AppShell>;
}

export default ProtectedRoute;
