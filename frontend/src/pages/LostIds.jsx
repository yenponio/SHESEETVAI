import LostIdPanel from "../components/dashboard/LostIdPanel";
import { PageHeading } from "../components/UI";

export default function LostIds() {
  return <><PageHeading title="Lost student IDs" description="Report lost ID cards and track whether they were replaced or found." /><LostIdPanel /></>;
}
