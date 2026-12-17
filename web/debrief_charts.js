// The debrief's charts, drawn as inline SVG with no libraries. Every chart is
// drawn for a given width ``w`` and font size ``fs`` in CSS pixels, so its text
// stays readable: the screen redraws on resize and the print sheet draws at a
// fixed size. Colour is never the only cue: every mark has a text label, and
// every chart carries a text alternative (role="img" and aria-label).

import { product } from "./product_end.js";

const NS = "http://www.w3.org/2000/svg";
const INK = "#1C2740";
const MUTED = "#55607A";
const TRACK = "rgba(28, 39, 64, 0.09)";
const BLUE = "#2F4FB5";
const BAD = "#B23A2A";
const DISC = { engineering: "#2F4FB5", sales: "#E3B34C", finance: "#3E9E72", compliance: "#1C2740",
  operations: "#C0533A", people: "#D9688F", data_ai: "#6B4FA0" };

/** Create an SVG element: s("rect", {x: 1}, child, "text"). */
export function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(typeof kid === "object" ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const tip = (text) => s("title", {}, text);
const r1 = (n) => Math.round(n * 10) / 10;

function frame(w, height, alt, ...kids) {
  return s("svg", { viewBox: `0 0 ${r1(w)} ${r1(height)}`, width: r1(w), height: r1(height),
    role: "img", "aria-label": alt, class: "dchart", "font-family": "Schibsted Grotesk, system-ui, sans-serif" },
  tip(alt), ...kids);
}

function label(x, y, text, fs, attrs = {}) {
  return s("text", { x: r1(x), y: r1(y), "font-size": r1(fs), fill: INK, "dominant-baseline": "middle", ...attrs }, text);
}

/** Small grey text wrapped to the chart's width. Returns the element and its height. */
function caption(y, text, fs, w) {
  const per = Math.max(12, Math.floor(w / (fs * 0.5)));
  const lines = [];
  for (const word of text.split(" ")) {
    const last = lines.at(-1);
    if (last && (last + " " + word).length <= per) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  const el = s("text", { x: 0, y: r1(y), "font-size": r1(fs), fill: MUTED, "dominant-baseline": "middle" },
    lines.map((t, i) => s("tspan", { x: 0, dy: i ? r1(fs * 1.25) : 0 }, t)));
  return { el, height: lines.length * fs * 1.25 };
}

/** A bar from the baseline: square at the start, a small rounded data end. */
function bar(x, y, len, hgt, fill, extra = {}) {
  if (len <= 0) return null;
  const r = Math.min(4, hgt / 2, len);
  const d = `M${r1(x)},${r1(y)} h${r1(len - r)} a${r},${r} 0 0 1 ${r},${r} v${r1(hgt - 2 * r)} `
    + `a${r},${r} 0 0 1 ${-r},${r} h${r1(-(len - r))} z`;
  return s("path", { d, fill, ...extra });
}

/** Horizontal bars, one row per item: name, bar, value text. When the names
 * are too long for the width, each name sits on its own line above its bar. */
function rows(items, { w, fs, max, color, value, name = (i) => i.label, overlay }) {
  const texts = items.map(value);
  const want = fs * 0.56 * Math.max(...items.map((i) => name(i).length), 4) + fs * 0.6;
  const stacked = want > w * 0.4;
  const nameW = stacked ? 0 : want;
  const valW = fs * 0.5 * Math.max(...texts.map((t) => t.length)) + fs * 0.6;
  const rowH = stacked ? fs * 3.1 : fs * 2.1;
  const track = Math.max(10, w - nameW - valW);
  const top = max || 1;
  const kids = items.flatMap((it, i) => {
    const y = i * rowH;
    const bh = fs * 1.05;
    const by = stacked ? y + fs * 1.6 : y + (rowH - bh) / 2;
    const len = (track * it._v) / top;
    return [
      label(0, stacked ? y + fs * 0.8 : y + rowH / 2, name(it), fs),
      s("rect", { x: r1(nameW), y: r1(by), width: r1(track), height: r1(bh), rx: 3, fill: TRACK }),
      s("g", {}, tip(`${name(it)}: ${texts[i]}`), bar(nameW, by, len, bh, color(it)),
        overlay ? overlay(it, nameW, by, bh, track, top) : null),
      label(nameW + Math.max(len, 0) + fs * 0.4, by + bh / 2, texts[i], fs * 0.9, { fill: MUTED }),
    ];
  });
  return { kids, height: items.length * rowH };
}

/** Which disciplines did the work: moves per discipline, then how the hits landed. */
export function coverage(p, { w, fs }) {
  const items = p.data.map((d) => ({ ...d, _v: d.uses }));
  const max = Math.max(...items.map((i) => i.uses), 1);
  const out = rows(items, { w, fs, max, color: (i) => DISC[i.id] || BLUE,
    value: (i) => `${i.uses} move${i.uses === 1 ? "" : "s"}` });
  const m = p.metrics;
  const total = m.strong + m.even + m.weak;
  const y0 = out.height + fs * 1.2;
  const hits = [];
  if (total) {
    const parts = [["Strong", m.strong, BLUE], ["Even", m.even, "#B9B0A0"], ["Weak", m.weak, BAD]];
    let x = 0;
    hits.push(label(0, y0, "How the hits landed", fs * 0.9, { "font-weight": 650 }));
    for (const [name, n, fill] of parts) {
      const len = (w * n) / total;
      if (len > 0) hits.push(s("rect", { x: r1(x), y: r1(y0 + fs * 0.9), width: r1(Math.max(len - 2, 1)),
        height: r1(fs * 0.9), rx: 2, fill }, tip(`${name}: ${n}`)));
      x += len;
    }
    hits.push(label(0, y0 + fs * 2.6, `Strong ${m.strong} · Even ${m.even} · Weak ${m.weak}`, fs * 0.9, { fill: MUTED }));
  }
  return frame(w, total ? y0 + fs * 3.3 : out.height, p.alt, ...out.kids, ...hits);
}

/** Problems faced, dodged and met again at the AGM: one row per problem type. */
export function problems(p, { w, fs }) {
  const nameW = Math.min(w * 0.3, fs * 8);
  const narrow = (w - nameW) * 0.25 < fs * 6;
  const share = [0.4, 0.25, 0.35];
  const at = [nameW, nameW + (w - nameW) * share[0], nameW + (w - nameW) * (share[0] + share[1])];
  const col = (w - nameW) * share[0];
  const rowH = fs * 2.1;
  const head = fs * 1.6;
  const pip = Math.min(fs * 0.85, rowH * 0.45);
  const heads = narrow ? ["Faced", "Away", "AGM"] : ["Faced", "Walked away", "At the AGM"];
  const kids = heads.map((t, i) => label(at[i], head / 2, t, fs * 0.85, { fill: MUTED, "font-weight": 650 }));
  p.data.forEach((t, i) => {
    const y = head + i * rowH;
    const cy = y + rowH / 2;
    if (t.punished) kids.push(s("rect", { x: 0, y: r1(y + 1), width: r1(w), height: r1(rowH - 2), rx: 4,
      fill: "rgba(178, 58, 42, 0.10)" }));
    kids.push(label(fs * 0.2, cy, t.label, fs));
    const fits = Math.max(1, Math.floor((col - fs * 2.2) / (pip * 1.4)));
    const pips = (n, x, draw, room = fits) => {
      for (let k = 0; k < Math.min(n, room); k++) kids.push(draw(x + k * pip * 1.4, cy));
      if (n > room) kids.push(label(x + Math.max(room, 0) * pip * 1.4, cy, `+${n - Math.max(room, 0)}`, fs * 0.8, { fill: MUTED }));
    };
    const lost = t.faced - t.won;
    pips(t.won, nameW, (x, c) => s("rect", { x: r1(x), y: r1(c - pip / 2), width: r1(pip), height: r1(pip), rx: 2, fill: BLUE }));
    pips(lost, nameW + Math.min(t.won, fits) * pip * 1.4, (x, c) => s("rect", { x: r1(x + 1), y: r1(c - pip / 2 + 1),
      width: r1(pip - 2), height: r1(pip - 2), rx: 2, fill: "none", stroke: BLUE, "stroke-width": 2 }), fits - t.won);
    if (!t.faced) kids.push(label(nameW, cy, "–", fs, { fill: MUTED }));
    pips(t.dodged, at[1], (x, c) => s("path", { d: `M${r1(x)},${r1(c - pip / 2)} l${r1(pip)},${r1(pip)} `
      + `M${r1(x + pip)},${r1(c - pip / 2)} l${r1(-pip)},${r1(pip)}`, stroke: BAD, "stroke-width": 2.5, "stroke-linecap": "round" }));
    if (!t.dodged) kids.push(label(at[1], cy, "–", fs, { fill: MUTED }));
    if (t.agm) {
      const text = t.punished ? "Came back" : "Round";
      kids.push(s("g", {}, tip(`${t.label} was a round at the AGM${t.punished ? ", after you walked away from it" : ""}`),
        s("rect", { x: r1(at[2]), y: r1(cy - fs * 0.7), width: r1(fs * (text.length * 0.47 + 1)),
          height: r1(fs * 1.4), rx: r1(fs * 0.7), fill: t.punished ? BAD : INK }),
        label(at[2] + fs * 0.5, cy, text, fs * 0.8, { fill: "#F6F0E4", "font-weight": 650 })));
    } else kids.push(label(at[2], cy, "–", fs, { fill: MUTED }));
    kids.push(s("title", {}, `${t.label}: faced ${t.faced}, won ${t.won}, walked away ${t.dodged}`));
  });
  const note = caption(head + p.data.length * rowH + fs, "Filled: won · Outline: lost · Cross: walked away", fs * 0.8, w);
  kids.push(note.el);
  return frame(w, head + p.data.length * rowH + fs * 0.6 + note.height, p.alt, ...kids);
}

/** Product readiness week by week, with the board's bands marked. */
export function readiness(p, { w, fs }) {
  const left = fs * 2.6;
  const right = fs * 2.6;
  const top = fs;
  const hgt = Math.max(fs * 9, Math.min(w * 0.42, fs * 16));
  const bottom = fs * 2.4;
  const pw = w - left - right;
  const x = (wk) => left + (pw * wk) / Math.max(p.weeks, 1);
  const y = (v) => top + hgt - (hgt * v) / 100;
  const kids = [];
  for (const v of [0, 50, 100]) {
    kids.push(s("line", { x1: r1(left), x2: r1(left + pw), y1: r1(y(v)), y2: r1(y(v)), stroke: TRACK, "stroke-width": 1 }));
    kids.push(label(left - fs * 0.4, y(v), `${v}%`, fs * 0.8, { fill: MUTED, "text-anchor": "end" }));
  }
  for (const b of p.marks) {
    kids.push(s("line", { x1: r1(left), x2: r1(left + pw), y1: r1(y(b.from)), y2: r1(y(b.from)), stroke: "#E3B34C",
      "stroke-width": 1.5, "stroke-dasharray": "5 4" }));
    kids.push(label(left + fs * 0.3, y(b.from) - fs * 0.6, `${b.label} from ${b.from}%`, fs * 0.78, { fill: MUTED }));
  }
  const step = pw / Math.max(p.weeks, 1) < fs * 1.6 ? 2 : 1;
  for (let wk = 0; wk <= p.weeks; wk += step) {
    kids.push(label(x(wk), top + hgt + fs * 0.9, String(wk), fs * 0.8, { fill: MUTED, "text-anchor": "middle" }));
  }
  kids.push(label(left + pw / 2, top + hgt + fs * 1.9, "Week", fs * 0.8, { fill: MUTED, "text-anchor": "middle" }));
  const pts = p.data.map((d) => [x(d.week), y(d.value)]);
  if (pts.length > 1) {
    const line = pts.map(([a, b], i) => `${i ? "L" : "M"}${r1(a)},${r1(b)}`).join(" ");
    kids.push(s("path", { d: `${line} L${r1(pts.at(-1)[0])},${r1(y(0))} L${r1(pts[0][0])},${r1(y(0))} z`,
      fill: "rgba(47, 79, 181, 0.10)" }));
    kids.push(s("path", { d: line, fill: "none", stroke: BLUE, "stroke-width": 2, "stroke-linejoin": "round" }));
  }
  p.data.forEach((d, i) => kids.push(s("circle", { cx: r1(pts[i][0]), cy: r1(pts[i][1]), r: r1(Math.max(4, fs * 0.3)),
    fill: BLUE, stroke: "#F6F0E4", "stroke-width": 2 }, tip(`Week ${d.week}: ${d.value}% ready`))));
  const last = p.data.at(-1);
  if (last) kids.push(label(pts.at(-1)[0] + fs * 0.5, pts.at(-1)[1], `${last.value}%`, fs, { "font-weight": 700 }));
  return frame(w, top + hgt + bottom, p.alt, ...kids);
}

/** AI moves with and without governance, and how many misfired. */
export function governance(p, { w, fs }) {
  const items = p.data.map((d) => ({ ...d, _v: d.risky }));
  const max = Math.max(...items.map((i) => i.risky), 1);
  const out = rows(items, { w, fs, max, color: (i) => (i.id === "with" ? INK : "#8C93A6"),
    value: (i) => `${i.risky} used, ${i.misfires} misfired`,
    overlay: (it, x0, by, bh, track, top) => (it.misfires
      ? bar(x0 + (track * (it.risky - it.misfires)) / top, by, (track * it.misfires) / top, bh, BAD) : null) });
  const m = p.metrics;
  const note = caption(out.height + fs * 0.9,
    `Compliance or a safeguard was in ${m.governed} of ${m.encounters} encounters. Red: misfired.`, fs * 0.85, w);
  return frame(w, out.height + fs * 0.6 + note.height, p.alt, ...out.kids, note.el);
}

/** Encounters per colleague, then the most tired squad member going into each one. */
export function rotation(p, { w, fs }) {
  const items = p.data.map((d) => ({ ...d, _v: d.encounters }));
  const max = Math.max(...items.map((i) => i.encounters), 1);
  const out = rows(items, { w, fs, max, name: (i) => i.name, color: (i) => DISC[i.discipline] || BLUE,
    value: (i) => `${i.encounters} encounter${i.encounters === 1 ? "" : "s"}` });
  const kids = [...out.kids];
  let height = out.height;
  if (p.trail.length > 1) {
    const y0 = height + fs * 1.4;
    const sh = fs * 4;
    const left = fs * 1.6;
    const x = (i) => left + ((w - left - fs) * i) / (p.trail.length - 1);
    const y = (v) => y0 + fs * 1.2 + sh - (sh * v) / p.max;
    kids.push(label(0, y0, "The most tired squad member going into each encounter", fs * 0.9, { "font-weight": 650 }));
    kids.push(s("line", { x1: r1(left), x2: r1(w - fs), y1: r1(y(p.tired_at)), y2: r1(y(p.tired_at)), stroke: BAD,
      "stroke-width": 1.5, "stroke-dasharray": "5 4" }));
    kids.push(label(left + fs * 0.3, y(p.tired_at) + fs * 0.7, "Tired from here up", fs * 0.78, { fill: BAD }));
    kids.push(label(left - fs * 0.3, y(0), "0", fs * 0.78, { fill: MUTED, "text-anchor": "end" }));
    kids.push(label(left - fs * 0.3, y(p.max), String(p.max), fs * 0.78, { fill: MUTED, "text-anchor": "end" }));
    const d = p.trail.map((t, i) => `${i ? "L" : "M"}${r1(x(i))},${r1(y(t.fatigue))}`).join(" ");
    kids.push(s("path", { d, fill: "none", stroke: INK, "stroke-width": 2, "stroke-linejoin": "round" }));
    p.trail.forEach((t, i) => kids.push(s("circle", { cx: r1(x(i)), cy: r1(y(t.fatigue)), r: 4,
      fill: t.fatigue >= p.tired_at ? BAD : INK }, tip(`Encounter ${i + 1}, week ${t.week}: tiredness ${t.fatigue} of ${p.max}`))));
    height = y0 + fs * 1.2 + sh + fs * 0.8;
  }
  return frame(w, height, p.alt, ...kids);
}

/** The pairs that shared a squad: how often, and how often they won. */
export function pairs(p, { w, fs }) {
  if (!p.data.length) {
    return frame(w, fs * 2, p.alt, label(0, fs, "No pairs shared a squad this quarter.", fs, { fill: MUTED }));
  }
  const items = p.data.map((d) => ({ ...d, _v: d.times }));
  const max = Math.max(...items.map((i) => i.times), 1);
  const tone = (i) => (i.kind === "friction" ? "#C0533A" : BLUE);
  const out = rows(items, { w, fs, max, name: (i) => i.name,
    color: (i) => (i.kind === "friction" ? "rgba(192, 83, 58, 0.35)" : "rgba(47, 79, 181, 0.35)"),
    value: (i) => `${i.kind === "friction" ? "clash" : "works well"}: ${i.times}, won ${i.wins}`,
    overlay: (it, x0, by, bh, track, top) => bar(x0, by, (track * it.wins) / top, bh, tone(it)) });
  const note = caption(out.height + fs * 0.9,
    "Light: encounters together · Solid: encounters won · Blue works well, red clashes", fs * 0.8, w);
  return frame(w, out.height + fs * 0.6 + note.height, p.alt, ...out.kids, note.el);
}

export const CHARTS = { coverage, problems, readiness, governance, rotation, pairs, product }; // product: product_end.js
