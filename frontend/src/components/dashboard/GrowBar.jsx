import { useEntrance } from "../../hooks/useEntrance";

// The filled part of a bar: grows from zero to `width` when it first appears.
export default function GrowBar({ width, className = "", delay = 0 }) {
  const on = useEntrance();
  return <span className={`grow-bar ${className}`} style={{ width: on ? width : 0, transitionDelay: `${delay}ms` }} />;
}
