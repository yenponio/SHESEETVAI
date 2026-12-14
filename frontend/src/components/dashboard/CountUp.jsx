import { useCountUp } from "../../hooks/useEntrance";

// Animates a number up from zero; keeps any suffix such as "%". Text stays as-is.
export default function CountUp({ value }) {
  const match = typeof value === "number" ? [null, String(value), ""] : String(value ?? "").match(/^(\d+(?:\.\d+)?)(%?)$/);
  const target = match ? Number(match[1]) : 0;
  const shown = useCountUp(target, 800);
  if (!match) return value;
  const decimals = match[1].includes(".") ? match[1].split(".")[1].length : 0;
  return `${shown.toFixed(decimals)}${match[2]}`;
}
