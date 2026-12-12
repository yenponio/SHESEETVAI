// Solid circular status indicators. Rules live in ../severity.js.
export function SeverityDot({ level, label, className = "" }) {
  return <span className={`sev-dot sev-${level} ${className}`} title={label} role="img" aria-label={label} />;
}

export function SeverityLegend({ className = "" }) {
  return <div className={`sev-legend ${className}`} aria-label="Violation status legend">
    <span><span className="sev-swatch sev-row-green" aria-hidden="true" />0 - Good standing</span>
    <span><span className="sev-swatch sev-row-yellow" aria-hidden="true" />1-2 - Minor</span>
    <span><span className="sev-swatch sev-row-red" aria-hidden="true" />3+ - Major threshold (3 minors = 1 major)</span>
  </div>;
}
