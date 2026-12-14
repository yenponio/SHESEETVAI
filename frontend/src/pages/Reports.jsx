import ReportsPanel from "../components/dashboard/ReportsPanel";
import { PageHeading } from "../components/UI";

// The same Reports section as on the Dashboard, on its own page.
export default function Reports() {
  return <><PageHeading title="Reports" description="Official PDF reports for a date range within the current or a selected academic period." /><ReportsPanel heading={false} /></>;
}
