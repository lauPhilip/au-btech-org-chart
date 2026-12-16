// Small, warm sounds made on the spot with the Web Audio API: no audio files,
// nothing downloaded, nothing licensed. Sound is off until the player turns it
// on, and the choice is kept in localStorage.
//   play(name)  step, door, recruit, hit, strong, weak, misfire, win, lose, click
//   isEnabled(), setEnabled(bool), setAmbience(bool) for a soft office hum.

const KEY = "oc-sound";
let enabled = read();
let ctx = null;
let out = null;
let hum = null;

function read() {
  try { return globalThis.localStorage?.getItem(KEY) === "1"; } catch { return false; }
}

export function isEnabled() {
  return enabled;
}

export function setEnabled(on) {
  enabled = Boolean(on);
  try { globalThis.localStorage?.setItem(KEY, enabled ? "1" : "0"); } catch { /* private mode */ }
  if (!enabled) setAmbience(false);
  else audio();
}

/** The audio graph, made on first use (browsers allow it after a tap). */
function audio() {
  const AC = globalThis.AudioContext || globalThis.webkitAudioContext;
  if (!AC) return null;
  try {
    if (!ctx) {
      ctx = new AC();
      // A gentle low-pass and a quiet master keep every sound soft and warm.
      const warm = ctx.createBiquadFilter();
      warm.type = "lowpass";
      warm.frequency.value = 3200;
      out = ctx.createGain();
      out.gain.value = 0.32;
      out.connect(warm).connect(ctx.destination);
    }
    if (ctx.state === "suspended") ctx.resume();
    return ctx;
  } catch {
    return null;
  }
}

function tone(ac, { f, to = f, at = 0, dur = 0.15, type = "sine", gain = 0.5 }) {
  const t = ac.currentTime + at;
  const osc = ac.createOscillator();
  const g = ac.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(f, t);
  if (to !== f) osc.frequency.exponentialRampToValueAtTime(to, t + dur);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(gain, t + Math.min(0.02, dur / 4));
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  osc.connect(g).connect(out);
  osc.start(t);
  osc.stop(t + dur + 0.05);
}

function noiseBuffer(ac, seconds, brown = false) {
  const buf = ac.createBuffer(1, Math.floor(ac.sampleRate * seconds), ac.sampleRate);
  const data = buf.getChannelData(0);
  let last = 0;
  for (let i = 0; i < data.length; i++) {
    const white = Math.random() * 2 - 1;
    last = brown ? (last + 0.02 * white) / 1.02 : white;
    data[i] = brown ? last * 3.5 : white;
  }
  return buf;
}

function noise(ac, { at = 0, dur = 0.08, freq = 900, q = 1, gain = 0.3 }) {
  const t = ac.currentTime + at;
  const src = ac.createBufferSource();
  src.buffer = noiseBuffer(ac, dur + 0.05);
  const bp = ac.createBiquadFilter();
  bp.type = "bandpass";
  bp.frequency.value = freq;
  bp.Q.value = q;
  const g = ac.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(gain, t + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  src.connect(bp).connect(g).connect(out);
  src.start(t);
  src.stop(t + dur + 0.05);
}

const notes = (ac, list, type = "triangle", gain = 0.28, gap = 0.1, dur = 0.3) =>
  list.forEach((f, i) => tone(ac, { f, at: i * gap, dur, type, gain }));

const SOUNDS = {
  click: (ac) => tone(ac, { f: 1100, dur: 0.04, gain: 0.12 }),
  step: (ac) => noise(ac, { dur: 0.05, freq: 700, q: 2, gain: 0.12 }),
  door: (ac) => {
    noise(ac, { dur: 0.3, freq: 420, q: 0.7, gain: 0.14 });
    tone(ac, { f: 130, to: 95, at: 0.18, dur: 0.16, gain: 0.35 });
  },
  recruit: (ac) => notes(ac, [523, 659, 784], "triangle", 0.25, 0.09, 0.35),
  hit: (ac) => {
    tone(ac, { f: 170, to: 80, dur: 0.16, gain: 0.55 });
    noise(ac, { dur: 0.06, freq: 1500, gain: 0.08 });
  },
  strong: (ac) => {
    tone(ac, { f: 190, to: 90, dur: 0.16, gain: 0.55 });
    tone(ac, { f: 440, to: 880, at: 0.05, dur: 0.22, type: "triangle", gain: 0.22 });
  },
  weak: (ac) => tone(ac, { f: 210, to: 180, dur: 0.12, type: "triangle", gain: 0.2 }),
  misfire: (ac) => {
    tone(ac, { f: 380, to: 150, dur: 0.32, type: "sawtooth", gain: 0.12 });
    tone(ac, { f: 400, to: 160, dur: 0.32, type: "sawtooth", gain: 0.1 });
  },
  win: (ac) => notes(ac, [523, 659, 784, 1047], "triangle", 0.25, 0.12, 0.5),
  lose: (ac) => notes(ac, [392, 330, 262], "sine", 0.3, 0.18, 0.5),
};

export const NAMES = Object.keys(SOUNDS);

/** Play a sound by name. Does nothing when sound is off or unsupported. */
export function play(name) {
  if (!enabled || !SOUNDS[name]) return;
  const ac = audio();
  if (!ac) return;
  try { SOUNDS[name](ac); } catch { /* never let a sound break the game */ }
}

/** A very quiet room tone, like a distant office, looped. */
export function setAmbience(on) {
  if (!on) {
    if (hum) { try { hum.stop(); } catch { /* already stopped */ } hum = null; }
    return;
  }
  if (hum || !enabled) return;
  const ac = audio();
  if (!ac) return;
  try {
    hum = ac.createBufferSource();
    hum.buffer = noiseBuffer(ac, 4, true);
    hum.loop = true;
    const lp = ac.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.value = 380;
    const g = ac.createGain();
    g.gain.value = 0.05;
    hum.connect(lp).connect(g).connect(out);
    hum.start();
  } catch {
    hum = null;
  }
}
