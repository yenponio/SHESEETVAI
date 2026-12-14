import { EmptyState } from "../UI";
import { useEntrance } from "../../hooks/useEntrance";

// One row per school, largest first; bars grow in from zero when they first appear.
function Bars({ data }) {
  const on = useEntrance();
  const largest = Math.max(1, ...data.map(item => item.violations));
  const rows = [...data].sort((a, b) => b.violations - a.violations || a.college.localeCompare(b.college));
  return <ul className="school-chart list-unstyled mb-0" style={{ gridTemplateRows: `repeat(${Math.ceil(rows.length / 2)}, 1fr)` }}>{rows.map((item, index) => <li key={item.college} title={`${item.college}: ${item.violations} ${item.violations === 1 ? "violation" : "violations"}`}>
    <span>{item.college}</span>
    <div className="chart-track"><div className={`chart-fill ${index === 0 ? "chart-fill-top" : ""}`} style={{ width: on ? `${item.violations / largest * 100}%` : 0, transitionDelay: `${index * 60}ms` }} /></div>
    <strong>{item.violations}</strong>
  </li>)}</ul>;
}

export default function CollegeChart({ data = [] }) {
  return <><div className="dash-card-head"><h2 className="mb-0">Violations by school</h2></div>
    {data.length ? <Bars data={data} /> : <EmptyState icon="building" title="No violations yet" />}</>;
}
