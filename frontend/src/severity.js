// Violation-status rules shared by Dashboard, Students and Violation Records.
// They follow the backend rule in students/offenses.py: one official report is
// one minor violation; every 3 minors = 1 major equivalent.
export const MAJOR_THRESHOLD = 3;

// Student status from the accumulated official minor count: 0 green, 1-2 yellow, 3+ red.
export function studentSeverity(total) {
  const count = Number(total) || 0;
  if (count >= MAJOR_THRESHOLD) return { level: "red", label: "Major threshold reached" };
  if (count >= 1) return { level: "yellow", label: "Minor violations" };
  return { level: "green", label: "Good standing" };
}

// An official record is always an actual minor violation, so it is never green.
export function recordSeverity(studentTotal) {
  return (Number(studentTotal) || 0) >= MAJOR_THRESHOLD
    ? { level: "red", label: "Minor - student at major threshold" }
    : { level: "yellow", label: "Minor violation" };
}
