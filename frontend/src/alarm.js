// Warning siren for the kiosk ("wang wang wang"), made with the browser's Web Audio
// API so no sound file is needed. Plays through the kiosk computer's speaker.
let context = null;
let playing = null;

function audio() {
  const Ctx = typeof window !== "undefined" && (window.AudioContext || window.webkitAudioContext);
  if (!Ctx) return null;
  if (!context) context = new Ctx();
  if (context.state === "suspended") context.resume();
  return context;
}

// Three rising-and-falling wails, about 2 seconds in total.
export function playLostIdAlarm({ wails = 3, volume = 0.35 } = {}) {
  const ctx = audio();
  if (!ctx) return;
  playing?.stop();
  const start = ctx.currentTime + 0.02;
  const wail = 0.62;
  const end = start + wails * wail;

  const tone = ctx.createOscillator();
  tone.type = "sawtooth";
  const soften = ctx.createBiquadFilter();   // takes the harsh edge off the sawtooth
  soften.type = "lowpass";
  soften.frequency.value = 2400;
  const gain = ctx.createGain();

  for (let i = 0; i < wails; i++) {
    const t = start + i * wail;
    tone.frequency.setValueAtTime(620, t);
    tone.frequency.exponentialRampToValueAtTime(1150, t + wail * 0.45);
    tone.frequency.exponentialRampToValueAtTime(620, t + wail * 0.95);
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(volume, t + 0.05);
    gain.gain.setValueAtTime(volume, t + wail * 0.85);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + wail * 0.98);
  }

  tone.connect(soften).connect(gain).connect(ctx.destination);
  tone.start(start);
  tone.stop(end);
  playing = tone;
  tone.onended = () => { if (playing === tone) playing = null; };
}
