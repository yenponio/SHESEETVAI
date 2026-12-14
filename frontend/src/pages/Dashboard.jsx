import { useState } from "react";
import useLiveData from "../hooks/useLiveData";
import CollegeChart from "../components/dashboard/CollegeChart";
import ViolationOverview from "../components/dashboard/ViolationOverview";
import MetricCard from "../components/dashboard/MetricCard";
import ViolationTypesCard from "../components/dashboard/ViolationTypesCard";
import ComplianceCard from "../components/dashboard/ComplianceCard";
import RecentActivity from "../components/dashboard/RecentActivity";
import GateStatusCard from "../components/dashboard/GateStatusCard";
import LostIdQuickCard from "../components/dashboard/LostIdQuickCard";
import ReportsPanel from "../components/dashboard/ReportsPanel";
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
  const [refreshKey, setRefreshKey] = useState(0);
  const overview = useLiveData(`${STUDENT_API}dashboard/overview/?period=${period}`, refreshKey);
  const legacy = useLiveData(`${STUDENT_API}dashboard/`, refreshKey);
  const system = useLiveData(`${STUDENT_API}system-status/`, refreshKey);
  const camera = useLiveData("http://127.0.0.1:5000/camera-status", refreshKey);
  const d = overview.data;
  const loading = !d && !overview.error;
  const unavailable = !d && Boolean(overview.error);
  // With an academic period, "All time" and the totals mean the whole semester.
  const span = d?.academic_period ? "semester" : "all time";
  const periods = PERIODS.map(([key, label]) => [key, key === "all" && d?.academic_period ? "Whole semester" : label]);
  const periodLabel = periods.find(([key]) => key === period)[1];
  const todayText = new Date().toLocaleDateString("en-PH", { timeZone: "Asia/Manila", weekday: "long", month: "long", day: "numeric", year: "numeric" });
  const updated = overview.updatedAt?.toLocaleTimeString("en-PH", { timeZone: "Asia/Manila", hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const c = d?.compliance;

  return <>
    <div className="dashboard-header">
      <div>
        <p className="eyebrow mb-1">{todayText}</p>
        <h1 className="mb-1">{greeting()}, OSA</h1>
        <p className="text-muted small mb-0">Dress-code compliance, violations and gate activity at a glance.</p>
      </div>
      <div className="dashboard-controls">
        <div className="btn-group period-toggle" role="group" aria-label="Statistics period">
          {periods.map(([key, label]) => <button key={key} type="button" className={`btn btn-sm ${period === key ? "btn-primary" : "btn-outline-primary"}`} aria-pressed={period === key} onClick={() => setPeriod(key)}>{label}</button>)}
        </div>
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={() => setRefreshKey(key => key + 1)} title="Refresh dashboard statistics"><Icon name="arrow-clockwise" />Refresh</button>
        <span className="small text-muted text-nowrap">{updated ? `Updated ${updated}` : "Loading..."}</span>
      </div>
    </div>
    <ErrorState error={overview.error || system.error} />

    {/* Top: overview statistics */}
    <div className="row g-3 mb-4">
      <div className="col-sm-6 col-xl-3"><MetricCard title="Registered students" icon="people" loading={loading} unavailable={unavailable} value={d?.students.total}
        caption={d?.academic_period ? "All students; figures below: this semester" : "All time"} details={[["Compliant at latest review", d?.students.compliant, "green"], ["With violations", d?.students.with_violations, "yellow"], ["At major threshold (3+)", d?.students.at_major_threshold, "red"]]} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard title={`Official violations - ${periodLabel.toLowerCase()}`} icon="journal-check" loading={loading} unavailable={unavailable} value={d?.violations.period_total}
        caption="Each is a minor violation" details={[[`Minor violations (${span})`, d?.violations.all_time_minor], [`Major equivalents (${span})`, d?.violations.all_time_major_equivalents]]} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard title={`ID scans - ${periodLabel.toLowerCase()}`} icon="upc-scan" loading={loading} unavailable={unavailable} value={d?.gate.scans}
        caption="Recorded gate attempts" details={[["Entered (sensor-confirmed)", d?.gate.entered], ["Denied by OSA", d?.gate.denied], ["Did not enter / cancelled", d?.gate.not_entered]]} /></div>
      <div className="col-sm-6 col-xl-3"><MetricCard title={`Compliance - ${periodLabel.toLowerCase()}`} icon="shield-check" loading={loading} unavailable={unavailable}
        value={c ? (c.rate === null ? "No reviews" : `${c.rate}%`) : undefined} caption="Of OSA-reviewed inspections"
        details={[["Compliant", c?.compliant, "green"], ["Non-compliant", c?.non_compliant, "red"], ["Pending review", c?.pending]]} /></div>
    </div>

    {/* Middle: student ranking, then violations / compliance / schools */}
    <div className="mb-4"><ViolationOverview refreshKey={refreshKey} /></div>
    <div className="row g-4 mb-4">
      <div className="col-lg-6 col-xxl-4"><ViolationTypesCard data={d} loading={loading} periodLabel={periodLabel} /></div>
      <div className="col-lg-6 col-xxl-4"><ComplianceCard data={d} loading={loading} periodLabel={periodLabel} /></div>
      <div className="col-xxl-4"><section className="card h-100"><div className="card-body">{legacy.data ? <CollegeChart data={legacy.data.college_chart} /> : legacy.error ? <EmptyState title="Statistics unavailable" /> : <LoadingState />}</div></section></div>
    </div>

    {/* Lower: activity, system status, lost IDs, reports */}
    <div className="row g-4 mb-4">
      <div className="col-xl-8"><RecentActivity refreshKey={refreshKey} /></div>
      <div className="col-xl-4 d-flex flex-column gap-4"><GateStatusCard system={system} camera={camera} /><LostIdQuickCard system={system} /></div>
    </div>
    <ReportsPanel refreshKey={refreshKey} />
  </>;
}
