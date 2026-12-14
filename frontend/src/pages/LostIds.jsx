import LostIdPanel from "../components/dashboard/LostIdPanel";
import { PageHeading } from "../components/UI";

export default function LostIds() {
  return <><PageHeading title="Lost IDs" description="Lost ID cards are blocked at the scanner until found or replaced." /><LostIdPanel /></>;
}
