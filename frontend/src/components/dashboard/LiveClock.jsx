import { useEffect, useState } from "react";

// Large live date and time (Philippine time), updated every second.
export default function LiveClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  const zone = { timeZone: "Asia/Manila" };
  return <div className="live-clock" aria-live="off">
    <span className="live-clock-time">{now.toLocaleTimeString("en-PH", { ...zone, hour: "numeric", minute: "2-digit", second: "2-digit" })}</span>
    <span className="live-clock-date">{now.toLocaleDateString("en-PH", { ...zone, weekday: "long", month: "long", day: "numeric", year: "numeric" })}</span>
  </div>;
}
