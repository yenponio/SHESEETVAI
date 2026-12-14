// Sidebar navigation, grouped in the order an OSA administrator works:
// overview, students, records and reports, communication,
// then system administration. Routes are unchanged.
export const navigationGroups = [
  ["Overview", [["/dashboard", "grid-1x2", "Dashboard"]]],
  ["Student management", [["/students", "people", "Students"], ["/lost-ids", "person-badge", "Lost IDs"]]],
  ["Records and reports", [["/records", "journal-check", "Violation Records"], ["/reports", "file-earmark-text", "Reports"]]],
  ["System administration", [["/academic-periods", "calendar3", "Academic Periods"], ["/settings", "gear", "System Settings"]]],
];

// Flat list (page titles in the top bar).
export const navigation = navigationGroups.flatMap(([, items]) => items);
