// Plain-language labels for OSA decision codes stored by the backend.
const LABELS = {
  PENDING: "Waiting for decision",
  REJECTED: "No violation",
  CONFIRMED_ALLOW: "Violation - entry allowed",
  CONFIRMED_DENY: "Violation - entry denied",
  CONFIRMED: "Violation confirmed",
};

export function decisionLabel(code, empty = "Not reviewed") {
  if (!code) return empty;
  return LABELS[code] || String(code).replaceAll("_", " ").toLowerCase().replace(/^./, letter => letter.toUpperCase());
}
