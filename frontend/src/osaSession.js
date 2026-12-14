// The signed-in OSA account (remembered at login). Sensitive actions send it with
// the typed password; the backend verifies both against the stored password hash.
export function signedInEmail() {
  try { return localStorage.getItem("osaEmail") || ""; } catch { return ""; }
}
