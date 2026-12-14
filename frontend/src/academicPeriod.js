import { useSyncExternalStore } from "react";

// Which academic period the OSA workspace is *viewing*.
// null = the active (current) period: the backend default.
// { id, label, start_date, end_date } = an archived period (or "none" for records before periods
// existed), viewed read-only. Kept per browser tab so it never sticks around.
const KEY = "osaViewingPeriod";
const listeners = new Set();

function read() {
  try { return JSON.parse(sessionStorage.getItem(KEY)) || null; } catch { return null; }
}
let current = read();

export function getViewingPeriod() { return current; }

export function setViewingPeriod(period) {
  current = period ? { id: period.id, label: period.label, start_date: period.start_date || null, end_date: period.end_date || null } : null;
  try {
    if (current) sessionStorage.setItem(KEY, JSON.stringify(current)); else sessionStorage.removeItem(KEY);
  } catch { /* storage unavailable: keep in memory only */ }
  listeners.forEach(listener => listener());
}

function subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); }

export function useViewingPeriod() {
  return useSyncExternalStore(subscribe, getViewingPeriod, getViewingPeriod);
}

// Endpoints whose records belong to an academic period. Everything else
// (students, lost IDs, settings, gate, live review) is shared and unscoped.
const SCOPED = /\/api\/students\/(records|dashboard|audit|notifications|reports)\b/;

export function periodUrl(url, period = current) {
  if (!url || !period || !SCOPED.test(url)) return url;
  const separator = url.includes("?") ? "&" : "?";
  return `${url}${separator}academic_period=${encodeURIComponent(period.id)}`;
}
