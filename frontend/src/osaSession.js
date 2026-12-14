// The signed-in account (remembered at login). Sensitive actions send it with
// the typed password; the backend verifies both against the stored password hash.
export function signedInEmail() {
  try { return localStorage.getItem("osaEmail") || ""; } catch { return ""; }
}

// "OSA" (full workspace) or "GUARD" (gate review page only).
export function signedInRole() {
  try { return localStorage.getItem("osaRole") || "OSA"; } catch { return "OSA"; }
}

export function isSignedIn() {
  try { return localStorage.getItem("osaLoggedIn") === "true"; } catch { return false; }
}

export function signOut() {
  try { ["osaLoggedIn", "osaEmail", "osaRole"].forEach(key => localStorage.removeItem(key)); } catch { /* ignore */ }
}
