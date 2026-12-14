import ReportsPanel from "../components/dashboard/ReportsPanel";
import { PageHeading } from "../components/UI";

// The same Reports section as on the Dashboard, on its own page.
export default function Reports() {
  return <><PageHeading title="Reports" description="Download reports as PDF." /><ReportsPanel heading={false} /></>;
}
