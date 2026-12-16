// Checks the model's answer before it reaches a player. Anything that is not
// one short English sentence, or that invents numbers, is thrown away and the
// game shows its written line instead.

export const MAX_WORDS = 25;

// A short line of English almost always has one of these words in it.
const ENGLISH = new Set(("a an the i you we they he she it is are was be been " +
  "this that to of in on for with and but or not no your our my me us at by " +
  "from as so do does did have has had will can just all one more what who how " +
  "let get got here there now too very its it's i'm you're we're that's don't").split(" "));

// Letters we accept: plain ASCII plus the Danish letters in character names.
const ALLOWED = /^[A-Za-z0-9ÆØÅæøå .,!?;:'’\-–—()&]+$/;
const BANNED = /(as an ai|language model|https?:|www\.|<|>|\*|#|@|\bsorry\b.*\bcannot\b)/i;

/** Strip wrapping quotes, a leading "Name:" and extra whitespace. */
export function tidy(text) {
  let s = String(text ?? "").replace(/\s+/g, " ").trim();
  s = s.replace(/^[A-Z][\w ,.'’-]{0,40}:\s+/, "");
  s = s.replace(/^["“'‘]+|["”'’]+$/g, "").trim();
  if (s && !/[.!?]$/.test(s)) s += ".";
  return s;
}

/**
 * Return the cleaned line, or null if it fails any check.
 * `numbers` are the only numbers the engine supplied for this line.
 */
export function checkAnswer(text, numbers = []) {
  if (typeof text !== "string" || text.length > 400) return null;
  if (/[\r\n]/.test(text.trim())) return null;
  const s = tidy(text);
  if (s.length < 3 || !ALLOWED.test(s) || BANNED.test(s)) return null;

  // One sentence: terminal punctuation only at the end (ellipses allowed).
  const body = s.replace(/\.{3}|…/g, ",").slice(0, -1);
  if (/[.!?]\s/.test(body)) return null;

  const words = s.split(" ").filter(Boolean);
  if (words.length > MAX_WORDS) return null;
  const lower = words.map((w) => w.toLowerCase().replace(/[^a-z']/g, ""));
  if (!lower.some((w) => ENGLISH.has(w))) return null;

  const allowed = new Set(numbers.map(String));
  for (const n of s.match(/\d+/g) ?? []) if (!allowed.has(n)) return null;
  return s;
}
