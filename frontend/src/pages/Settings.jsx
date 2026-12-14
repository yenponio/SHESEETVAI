import useLiveData from "../hooks/useLiveData";
import { PageHeading, ErrorState } from "../components/UI";
import { STUDENT_API } from "../api";
import BarcodeSettingCard from "../components/BarcodeSettingCard";
import RainyModeCard from "../components/RainyModeCard";
import AutoPassCard from "../components/AutoPassCard";
import ServiceControlCard from "../components/ServiceControlCard";
import ChangePasswordCard from "../components/ChangePasswordCard";
import GateStatusCard from "../components/dashboard/GateStatusCard";

// System Settings on one screen: services, kiosk rules and password on the left, system status on the right.
export default function Settings() {
  const system = useLiveData(`${STUDENT_API}system-status/`);
  const camera = useLiveData("http://127.0.0.1:5000/camera-status");
  return <>
    <PageHeading title="System Settings" />
    <ErrorState error={system.error} />
    <div className="row g-3 settings-fit">
      <div className="col-xl-8 d-flex flex-column gap-3">
        <ServiceControlCard />
        <div>
          <h2 className="settings-group-title">Kiosk rules</h2>
          <div className="row g-3">
            <div className="col-md-4"><AutoPassCard /></div>
            <div className="col-md-4"><BarcodeSettingCard /></div>
            <div className="col-md-4"><RainyModeCard /></div>
          </div>
        </div>
        <ChangePasswordCard />
      </div>
      <div className="col-xl-4"><GateStatusCard system={system} camera={camera} /></div>
    </div>
  </>;
}
