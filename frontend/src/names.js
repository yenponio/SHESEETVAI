// Sorting helpers for student names stored as "First M. Last" or "Last, First M.".
const SUFFIXES = new Set(["jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"]);
// Words that belong to a compound surname: Dela Cruz, De Leon, Delos Santos, San Juan, Sta. Maria.
const PARTICLES = new Set(["de", "dela", "del", "delos", "de los", "la", "las", "los", "san", "santa", "sta", "sta.", "sto", "sto.", "van", "von", "di", "da"]);

export function surname(name) {
  const text = String(name || "").trim();
  if (text.includes(",")) return text.split(",")[0].trim();
  const words = text.split(/\s+/).filter(Boolean);
  while (words.length > 1 && SUFFIXES.has(words[words.length - 1].toLowerCase())) words.pop();
  let start = words.length - 1;
  while (start > 1 && PARTICLES.has(words[start - 1].toLowerCase())) start -= 1;
  return words.slice(start).join(" ");
}

// Surname first, then the full name, compared case- and accent-insensitively ("Suñga" sorts with "Sunga").
export function compareBySurname(a, b) {
  const options = { sensitivity: "base" };
  return surname(a).localeCompare(surname(b), "en", options) || String(a || "").localeCompare(String(b || ""), "en", options);
}
