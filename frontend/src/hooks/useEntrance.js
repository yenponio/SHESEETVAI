import { useEffect, useState } from "react";

const reduced = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// False on the first paint, true right after: lets CSS animate a chart in when it
// first appears (after login or a page refresh), not on every live update.
export function useEntrance() {
  const [on, setOn] = useState(reduced);
  useEffect(() => {
    let second;
    const first = requestAnimationFrame(() => { second = requestAnimationFrame(() => setOn(true)); });
    return () => { cancelAnimationFrame(first); cancelAnimationFrame(second); };
  }, []);
  return on;
}

// Counts from 0 up to `target` once, when the component first appears.
export function useCountUp(target, duration = 900) {
  const [value, setValue] = useState(() => (reduced() ? target : 0));
  const [started] = useState(() => performance.now());
  useEffect(() => {
    if (reduced()) { const id = requestAnimationFrame(() => setValue(target)); return () => cancelAnimationFrame(id); }
    let id;
    const tick = now => {
      const t = Math.min(1, (now - started) / duration);
      setValue(target * (1 - Math.pow(1 - t, 3)));
      if (t < 1) id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [target, duration, started]);
  return value;
}
