// Pictures for the product: the sketches, the prototype, the box mock-up, the
// whiteboard and a visiting customer, drawn in SVG in the game's palette
// (paper cream, honey wood, cardboard, navy ink and workwear blue). If a
// painted picture appears in the build later (art/scenes/product-sketch.jpg,
// product-prototype.jpg or product-box.jpg in manifest.json), it is used instead.

const NS = "http://www.w3.org/2000/svg";
const INK = "#1C2740", BLUE = "#2F4FB5", PAPER = "#FBF8F1", CREAM = "#F6F0E4", HONEY = "#E3B34C",
  WOOD = "#C99A5B", CARD = "#B98B5E", GREEN = "#3E9E72", RED = "#C0533A";

export const PAINTED = { sketch: "art/scenes/product-sketch.jpg", prototype: "art/scenes/product-prototype.jpg",
  box: "art/scenes/product-box.jpg" };

let painted = [];
fetch("manifest.json", { cache: "no-cache" }).then((r) => r.json()).then((m) => { painted = m.art || []; }).catch(() => {});

function el(tag, attrs = {}, ...kids) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...kids.flat().filter(Boolean));
  return node;
}

const line = { stroke: INK, "stroke-width": 2.2, "stroke-linejoin": "round", "stroke-linecap": "round" };

/** A brick seen from the front: a block with ``n`` studs on top. */
function brick(x, y, w, colour, n = 2) {
  const h = w * 0.55, stud = w / (n * 2.4);
  return el("g", {}, Array.from({ length: n }, (_, i) =>
    el("rect", { x: x + (w / n) * (i + 0.5) - stud, y: y - stud * 0.9, width: stud * 2, height: stud, rx: 1.5, fill: colour, ...line })),
  el("rect", { x, y, width: w, height: h, rx: 2.5, fill: colour, ...line }),
  el("path", { d: `M${x + 3} ${y + h - 4} h${w - 6}`, stroke: "rgba(28,39,64,0.25)", "stroke-width": 2 }));
}

function sketch(f) {
  return [el("rect", { x: 0, y: 0, width: 160, height: 120, fill: WOOD }),
    el("path", { d: "M0 18 H160 M0 62 H160 M0 104 H160", stroke: "rgba(28,39,64,0.12)", "stroke-width": 2 }),
    el("g", { transform: "rotate(-6 60 60)" }, el("rect", { x: 18, y: 18, width: 78, height: 86, fill: PAPER, ...line }),
      el("path", { d: "M32 70 h44 v22 h-44 z M38 64 h10 v6 M58 64 h10 v6", fill: "none", stroke: BLUE, "stroke-width": 2 }),
      el("path", { d: "M32 40 q18 -14 40 0", fill: "none", stroke: BLUE, "stroke-width": 2, "stroke-dasharray": "3 3" })),
    el("g", { transform: "rotate(8 118 58)" }, el("rect", { x: 92, y: 24, width: 54, height: 62, fill: CREAM, ...line }),
      f.includes("app_companion") ? el("rect", { x: 106, y: 36, width: 24, height: 38, rx: 4, fill: "none", stroke: BLUE, "stroke-width": 2 })
        : el("circle", { cx: 119, cy: 55, r: 14, fill: "none", stroke: HONEY, "stroke-width": 3 })),
    el("path", { d: "M70 112 L136 92 l6 4 l-64 22 z", fill: HONEY, ...line })];
}

function prototype(f) {
  const colour = f.includes("recycled_plastic") ? GREEN : BLUE;
  return [el("rect", { x: 0, y: 0, width: 160, height: 120, fill: CREAM }),
    el("rect", { x: 6, y: 78, width: 148, height: 16, fill: WOOD, ...line }),
    el("path", { d: "M18 94 v22 M142 94 v22", ...line }),
    brick(36, 58, 36, colour), brick(76, 58, 36, HONEY), brick(54, 38, 36, colour, 2), brick(118, 60, 24, RED, 1),
    f.includes("safety_connectors") ? el("circle", { cx: 72, cy: 30, r: 9, fill: "none", stroke: GREEN, "stroke-width": 3 }) : null,
    f.includes("app_companion") ? el("rect", { x: 122, y: 30, width: 18, height: 26, rx: 3, fill: INK, ...line }) : null];
}

function box(f) {
  return [el("rect", { x: 0, y: 0, width: 160, height: 120, fill: "#EDE4D2" }),
    el("path", { d: "M38 30 L108 22 L132 36 L62 44 Z", fill: "#CFA477", ...line }),
    el("path", { d: "M38 30 L62 44 L62 108 L38 94 Z", fill: CARD, ...line }),
    el("path", { d: "M62 44 L132 36 L132 100 L62 108 Z", fill: f.includes("premium_box") ? INK : "#D6B48C", ...line }),
    el("path", { d: "M74 56 L120 51 L120 88 L74 93 Z", fill: PAPER, ...line }),
    brick(82, 66, 16, BLUE, 1), brick(100, 64, 16, HONEY, 1),
    f.includes("premium_box") ? el("path", { d: "M96 40 L98 104", stroke: HONEY, "stroke-width": 5 }) : null,
    f.includes("recycled_plastic") ? el("circle", { cx: 50, cy: 62, r: 6, fill: GREEN, ...line }) : null];
}

function board(f, stage) {
  const notes = [HONEY, "#8FA7C8", "#F2C9C0", HONEY, "#BFD8B8"];
  return [el("rect", { x: 0, y: 0, width: 160, height: 120, fill: "#E3ECF8" }),
    el("rect", { x: 12, y: 12, width: 136, height: 92, rx: 3, fill: "#FFFFFF", ...line }),
    el("path", { d: "M24 30 h50 M24 42 h36 M24 54 h44", stroke: BLUE, "stroke-width": 2.5 }),
    notes.slice(0, 2 + f.length).map((c, i) => el("rect", { x: 86 + (i % 3) * 20, y: 24 + Math.floor(i / 3) * 24, width: 16, height: 16,
      fill: c, stroke: INK, "stroke-width": 1.5, transform: `rotate(${(i % 2 ? 4 : -5)} ${94 + (i % 3) * 20} ${32 + Math.floor(i / 3) * 24})` })),
    el("path", { d: `M24 86 h${30 + stage * 30}`, stroke: GREEN, "stroke-width": 6, "stroke-linecap": "round" }),
    el("path", { d: "M24 86 h96", stroke: "rgba(28,39,64,0.15)", "stroke-width": 6, "stroke-linecap": "round" })];
}

function customer() {
  return [el("rect", { x: 0, y: 0, width: 160, height: 160, fill: "#E3ECF8" }),
    el("path", { d: "M28 160 q4 -52 52 -56 q48 4 52 56 z", fill: CARD, ...line }),
    el("path", { d: "M68 106 l12 26 l12 -26", fill: PAPER, ...line }),
    el("circle", { cx: 80, cy: 70, r: 28, fill: "#E8C3A0", ...line }),
    el("path", { d: "M52 66 q4 -34 30 -32 q26 0 26 30 q-10 -14 -28 -14 q-16 0 -28 16 z", fill: "#6E5440", ...line }),
    el("path", { d: "M70 74 h2 M88 74 h2", stroke: INK, "stroke-width": 4, "stroke-linecap": "round" }),
    el("path", { d: "M72 86 q8 6 16 0", fill: "none", stroke: INK, "stroke-width": 2.2 }),
    el("rect", { x: 104, y: 116, width: 26, height: 34, rx: 3, fill: PAPER, ...line, transform: "rotate(-8 117 133)" })];
}

const DRAW = { sketch, prototype, box, board, customer };

/** The picture for a product thing: ``kind`` is sketch, prototype, box, board
 *  or customer; ``features`` change the drawing (a gift box gets a ribbon). */
export function productArt(kind, features = [], stage = 0) {
  if (PAINTED[kind] && painted.includes(PAINTED[kind])) {
    const pic = document.createElement("img");
    pic.src = PAINTED[kind];
    pic.alt = "";
    pic.className = "dlg-scene";
    return pic;
  }
  const tall = kind === "customer";
  return el("svg", { viewBox: `0 0 160 ${tall ? 160 : 120}`, class: `pd-art pd-art-${kind}`, role: "img",
    "aria-hidden": "true" }, DRAW[kind](features, stage));
}
