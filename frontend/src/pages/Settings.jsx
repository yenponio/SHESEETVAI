import { Link } from "react-router-dom";
import useLiveData from "../hooks/useLiveData";
import { PageHeading, Detail, ErrorState, Icon } from "../components/UI";
import { STUDENT_API } from "../api";
import BarcodeSettingCard from "../components/BarcodeSettingCard";
import RainyModeCard from "../components/RainyModeCard";
import AutoPassCard from "../components/AutoPassCard";
import ServiceControlCard from "../components/ServiceControlCard";
import ChangePasswordCard from "../components/ChangePasswordCard";
import GateStatusCard from "../components/dashboard/GateStatusCard";

// System Settings, grouped: start services, kiosk rules, status, then policy and account.
export default function Settings() {
  const system = useLiveData(`${STUDENT_API}system-status/`);
  const camera = useLiveData("http://127.0.0.1:5000/camera-status");
  return <>
    <PageHeading title="System Settings" description="Start the gate and email, set kiosk rules and check the system." />
    <ErrorState error={system.error} />
    <div className="row g-4">
      <div className="col-12"><ServiceControlCard /></div>

      <div className="col-12"><h2 className="settings-group-title">Kiosk rules</h2></div>
      <div className="col-lg-4"><AutoPassCard /></div>
      <div className="col-lg-4"><BarcodeSettingCard /></div>
      <div className="col-lg-4"><RainyModeCard /></div>

      <div className="col-12"><h2 className="settings-group-title">Status and policy</h2></div>
      <div className="col-lg-6"><GateStatusCard system={system} camera={camera} /></div>
      <div className="col-lg-6 d-flex flex-column gap-4">
        <section className="card"><div className="card-body">
          <h2><Icon name="journal-check" /> Violation rules</h2>
          <p className="small">If the AI passes a student, the gate opens automatically. If it finds a violation, OSA decides. A violation becomes official when OSA confirms it and the student enters. One per student per day.</p>
          <dl className="detail-list">
            <Detail label="Major equivalent">Every 3 minor violations</Detail>
            <Detail label="Counted per">Academic period (<Link to="/academic-periods">manage</Link>)</Detail>
            <Detail label="Timezone">{system.data?.timezone}</Detail>
          </dl>
        </div></section>
        <ChangePasswordCard />
      </div>
    </div>
  </>;
}
