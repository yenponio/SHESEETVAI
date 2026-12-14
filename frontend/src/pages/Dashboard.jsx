import { useState } from "react";
import useLiveData from "../hooks/useLiveData";
import CollegeChart from "../components/dashboard/CollegeChart";
import ViolationOverview from "../components/dashboard/ViolationOverview";
import MetricCard from "../components/dashboard/MetricCard";
import ViolationTypesCard from "../components/dashboard/ViolationTypesCard";
import ComplianceCard from "../components/dashboard/ComplianceCard";
import LiveClock from "../components/dashboard/LiveClock";
import { ErrorState, EmptyState, LoadingState, Icon } from "../components/UI";
import { STUDENT_API } from "../api";
import { getViewingPeriod } from "../academicPeriod";

const PERIODS = [["today", "Today"], ["week", "This week"], ["month", "This month"], ["all", "All time"]];

function greeting() {
  const hour = Number(new Date().toLocaleString("en-US", { timeZone: "Asia/Manila", hour: "numeric", hour12: false })) % 24;
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

export default function Dashboard() {
  // An archived semester has nothing "today": open it on the whole semester.
  const [period, setPeriod] = useState(() => (getViewingPeriod() ? "all" : "today"));
  const refreshKey = 0;
  const overview = useLiveData(`${STUDENT_API}dashboard/overview/?period=${period}`, refreshKey);
  const legacy = useLiveData(`${STUDENT_API}dashboard/`, refreshKey);
  const system = useLiveData(`${STUDENT_API}system-status/`, refreshKey);
  const d = overview.data;
  const loading = !d && !overview.error;
  const unavailable = !d && Boolean(overview.error);
  // With an academic period, "All time" and the totals mean the whole semester.
  const span = d?.academic_period ? "semester" : "all time";
  const periods = PERIODS.map(([key, label]) => [key, key === "all" && d?.academic_period ? "Whole semester" : label]);
  const periodLabel = periods.find(([key]) => key === period)[1];
  const c = d?.compliance;

  return <>
    <div className="dashboard-header dashboard-compact-header">
      <div>
        <h1 className="mb-1">{greeting()}, OSA</h1>
      </div>
      <div className="dashboard-controls">
        <div className="btn-group period-toggle" role="group" aria-label="Statistics period">
          {periods.map(([key, label]) => <button key={key} type="button" className={`btn btn-sm ${period === key ? "btn-primary" : "btn-outline-primary"}`} aria-pressed={period === key} onClick={() => setPeriod(key)}>{label}</button>)}
        </div>
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={() => window.location.reload()} title="Reload the page"><Icon name="arrow-clockwise" />Refresh</button>
        <LiveClock />
      </div>
    </div>
    <ErrorState error={overview.error || system.error} />

    {/* Key numbers */}
    <div className="row g-3 mb-3">
      <div className="col-sm-6 col-xl-3"><MetricCard key={period} title="Registered students" icon="people" loading={loading} unavailable={unavailable} value={d?.students.total}
        line={`${d?.students.with_violations ?? 0} with violations`} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard key={period} title={`Violations - ${periodLabel.toLowerCase()}`} icon="journal-check" loading={loading} unavailable={unavailable} value={d?.violations.period_total}
        line={`${span === "semester" ? "Semester" : "All time"}: ${d?.violations.all_time_minor ?? 0} minor · ${d?.violations.all_time_major_equivalents ?? 0} major`} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard key={period} title={`ID scans - ${periodLabel.toLowerCase()}`} icon="upc-scan" loading={loading} unavailable={unavailable} value={d?.gate.scans}
        line={`${d?.gate.entered ?? 0} entered · ${d?.gate.denied ?? 0} denied`} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard key={period} title={`Compliance - ${periodLabel.toLowerCase()}`} icon="shield-check" loading={loading} unavailable={unavailable}
        value={c ? (c.rate === null ? "No reviews" : `${c.rate}%`) : undefined}
        line={`${c?.compliant ?? 0} compliant · ${c?.non_compliant ?? 0} not compliant`} /></div>
    </div>

    {/* Students needing attention, and compliance with lost IDs */}
    <div className="row g-3 mb-3">
      <div className="col-xl-8"><ViolationOverview key={period} refreshKey={refreshKey} /></div>
      <div className="col-xl-4"><ComplianceCard key={period} data={d} loading={loading} lostIds={system.data?.lost_ids_open} /></div>
    </div>

    {/* Most common violations and schools */}
    <div className="row g-3">
      <div className="col-lg-6"><ViolationTypesCard key={period} data={d} loading={loading} /></div>
      <div className="col-lg-6"><section className="card h-100 dash-card"><div className="card-body d-flex flex-column">{legacy.data ? <CollegeChart key={period} data={legacy.data.college_chart} /> : legacy.error ? <EmptyState title="Statistics unavailable" /> : <LoadingState />}</div></section></div>
    </div>
  </>;
}
