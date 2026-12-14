import { useEffect, useState } from "react";
import { periodUrl, useViewingPeriod } from "../academicPeriod";

// Poll after each request completes so slow responses cannot overlap.
// Changing refreshKey re-fetches immediately while keeping the current data on screen.
// Semester-specific endpoints follow the academic period being viewed (default: active).
export default function useLiveData(baseUrl, refreshKey = 0, intervalMs = 5000) {
  const viewing = useViewingPeriod();
  const url = periodUrl(baseUrl, viewing);
  const [state, setState] = useState({ url, data: null, error: "", updatedAt: null });

  useEffect(() => {
    if (!url) return undefined;   // No URL (e.g. an invalid date range): stay idle.
    let disposed = false;
    let timer;
    let active = false;
    let controller;

    async function refresh() {
      if (disposed || active) return;
      clearTimeout(timer);
      active = true;
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch(url, { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("Request failed");
        const data = await response.json();
        if (!disposed) setState({ url, data, error: "", updatedAt: new Date() });
      } catch {
        if (!disposed) setState(previous => ({
          url,
          data: previous.url === url ? previous.data : null,
          updatedAt: previous.url === url ? previous.updatedAt : null,
          error: "Unable to refresh data. Displayed data may be outdated. Retrying automatically.",
        }));
      } finally {
        clearTimeout(timeout);
        active = false;
        if (!disposed) timer = setTimeout(refresh, intervalMs);
      }
    }

    function onVisible() {
      if (document.visibilityState === "visible") refresh();
    }
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      disposed = true;
      clearTimeout(timer);
      controller?.abort();
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [url, refreshKey, intervalMs]);

  return state.url === url ? state : { data: null, error: "", updatedAt: null };
}
