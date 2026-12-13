// Spoken kiosk prompts using the browser's built-in Web Speech API.
// Audio plays through the kiosk computer's default speaker.

// Female voices, best first. "Online (Natural)" voices are offered by Microsoft
// Edge and need internet; Zira is built into Windows and works offline.
const FEMALE_VOICES = [
  /Rosa.*Natural/i,       // English (Philippines)
  /Aria.*Natural/i,
  /Jenny.*Natural/i,
  /Zira/i,
  /Google US English/i,   // Chrome's built-in voice (female)
  /female|Samantha|Hazel|Susan|Catherine|Karen|Moira|Tessa/i,
];

function voices() {
  return typeof window !== "undefined" && "speechSynthesis" in window
    ? window.speechSynthesis.getVoices().filter(v => v.lang?.startsWith("en"))
    : [];
}

function pickVoice({ offlineOnly = false } = {}) {
  const list = voices().filter(v => !offlineOnly || v.localService);
  for (const pattern of FEMALE_VOICES) {
    const match = list.find(v => pattern.test(v.name));
    if (match) return match;
  }
  return null;
}

// Browsers load the voice list asynchronously; ask early so it is ready
// by the first scan.
if (typeof window !== "undefined" && "speechSynthesis" in window) {
  window.speechSynthesis.getVoices();
  window.speechSynthesis.addEventListener?.("voiceschanged", () => window.speechSynthesis.getVoices());
}

export function timeGreeting(date = new Date()) {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export function speak(text) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const synth = window.speechSynthesis;
  synth.cancel(); // never queue behind an older prompt

  const say = (voice, isRetry) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = voice?.lang || "en-US";
    utterance.rate = 0.95;
    if (voice) utterance.voice = voice;
    // An online voice fails without internet: retry once with an offline voice.
    utterance.onerror = event => {
      if (isRetry || event.error === "interrupted" || event.error === "canceled") return;
      say(pickVoice({ offlineOnly: true }), true);
    };
    synth.speak(utterance);
  };
  say(pickVoice(), false);
}

// Make a stored name sound natural: "DELA CRUZ, JUAN" -> "Juan Dela Cruz".
export function spokenName(name) {
  let text = String(name || "").trim().replace(/\s+/g, " ");
  if (!text) return "";
  const comma = text.indexOf(",");
  if (comma > 0) text = `${text.slice(comma + 1).trim()} ${text.slice(0, comma).trim()}`.trim();
  // All-caps words can be read as acronyms (spelled letter by letter).
  if (text === text.toUpperCase()) {
    text = text.toLowerCase().replace(/(^|[\s\-'])(\p{L})/gu, (m, sep, ch) => sep + ch.toUpperCase());
  }
  return text;
}

export function announceStandOnArea(name) {
  const who = spokenName(name);
  speak(`${timeGreeting()}${who ? `, ${who}` : ""}. Please stand on the designated area.`);
}
