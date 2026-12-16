// Builds the model prompt from structured fields only. Every field is checked
// against an allow-list or a strict pattern, and nothing the player types is
// ever passed on, so the Worker cannot be used as a free chatbot.

import { CHARACTERS, COLLEAGUES, SPEAKERS, resolveColleague, resolveSpeaker } from "./personas.js";

const COLLEAGUE_IDS = Object.keys(COLLEAGUES);
const CHARACTER_IDS = Object.keys(CHARACTERS);

// Names from org_chart/content/moves.yaml and problems.yaml.
export const MOVES = new Set([
  "Coffee Break", "Root Cause", "Prototype", "Design Review", "Refactor",
  "Automated Tests", "Architecture", "Pitch", "Discount", "Key Account",
  "Cold Call", "Demo Day", "Partnership", "Business Case", "Cost Cut",
  "Capital Plan", "Budget Review", "Cash Flow", "Scenario Plan", "Audit Trail",
  "Risk Register", "Policy as Code", "Contract Review", "Due Diligence",
  "Legal Hold", "Five Whys", "Kanban", "Lean Line", "One-to-one",
  "Training Day", "Culture Reset", "Auto-Summarise", "Forecast", "Fine-Tune",
  "Data Clean-up", "Dashboard", "Model Audit",
]);
export const ATTACKS = new Set([
  "Request Documentation", "Sample Testing", "Undercut", "Glossy Brochure",
  "Outage", "Batch Job Failed", "Freeze", "Variance Report", "Backlog",
  "Burnout", "One More Deadline", "Leak", "Confident Nonsense",
]);
export const MOODS = new Set([
  "confident", "smug", "worried", "tense", "relieved", "amused",
  "impatient", "sceptical", "warm", "grudging", "proud", "tired",
]);
const VALUES = new Set(["purpose", "pay", "growth", "flexibility"]);
const OUTCOMES = { yes: "You agree to join.", no: "You turn the offer down.",
  maybe: "You are tempted but not yet convinced." };

// The moments that may use a live line, who may speak in each, and the task.
export const KINDS = {
  rival_mock: { speakers: ["rival_pitch"], needs: ["squad"],
    task: (c) => `Mock the squad the project lead brought to the trade fair: ${c.squad}.` },
  undercut: { speakers: ["rival_pitch"], needs: [],
    task: () => "You have just undercut the squad's price, so their pitch looks expensive." },
  recruit_reply: { speakers: COLLEAGUE_IDS, needs: ["value", "outcome"],
    task: (c) => `The project lead asks you to join their squad, appealing to ${c.value}. ${OUTCOMES[c.outcome]} Reply to them.` },
  agm_comment: { speakers: ["agm"], needs: [],
    task: (c) => `Comment on the project at the annual general meeting${c.round ? `, round ${c.round}` : ""}.` },
  attack: { speakers: CHARACTER_IDS, needs: ["attack", "target"],
    task: (c) => `You use ${c.attack} on ${c.target}${c.morale !== undefined ? `, who loses ${c.morale} morale` : ""}. Taunt them.` },
  misfire: { speakers: COLLEAGUE_IDS, needs: ["move", "target"],
    task: (c) => `Your AI-driven ${c.move} misfired and hit your own colleague ${c.target}. React.` },
  solved: { speakers: CHARACTER_IDS, needs: [],
    task: () => "The project lead's squad has just solved you. Concede, in character." },
  won: { speakers: COLLEAGUE_IDS, needs: ["problem"],
    task: (c) => `Your squad has just beaten ${c.problem}. Celebrate briefly.` },
  lost: { speakers: CHARACTER_IDS, needs: [],
    task: () => "The project lead's squad has run out of morale. Gloat, briefly." },
};

const SMALL_INT = (v, max) => Number.isInteger(v) && v >= 0 && v <= max;

/** Check the structured context. Returns { ctx, numbers } or { error }. */
export function readContext(body) {
  const ctx = {};
  const numbers = [];
  if (body.target !== undefined) {
    const id = resolveColleague(body.target);
    if (!id) return { error: "target" };
    ctx.target = COLLEAGUES[id].name;
  }
  if (body.squad !== undefined) {
    if (!Array.isArray(body.squad) || body.squad.length < 1 || body.squad.length > 6) return { error: "squad" };
    const ids = body.squad.map(resolveColleague);
    if (ids.includes(null)) return { error: "squad" };
    ctx.squad = ids.map((id) => `${COLLEAGUES[id].name} (${COLLEAGUES[id].role})`).join(", ");
  }
  if (body.problem !== undefined) {
    const id = resolveSpeaker(body.problem);
    if (!id || !Object.hasOwn(CHARACTERS, id)) return { error: "problem" };
    ctx.problem = CHARACTERS[id].name;
  }
  if (body.move !== undefined && !MOVES.has(body.move)) return { error: "move" };
  if (body.attack !== undefined && !ATTACKS.has(body.attack)) return { error: "attack" };
  if (body.value !== undefined && !VALUES.has(body.value)) return { error: "value" };
  if (body.outcome !== undefined && !Object.hasOwn(OUTCOMES, body.outcome)) return { error: "outcome" };
  if (body.mood !== undefined && !MOODS.has(body.mood)) return { error: "mood" };
  for (const key of ["move", "attack", "value", "outcome", "mood"]) {
    if (body[key] !== undefined) ctx[key] = body[key];
  }
  if (body.morale !== undefined) {
    if (!SMALL_INT(body.morale, 999)) return { error: "morale" };
    ctx.morale = body.morale;
    numbers.push(body.morale);
  }
  if (body.round !== undefined) {
    if (!SMALL_INT(body.round, 9)) return { error: "round" };
    ctx.round = body.round;
    numbers.push(body.round);
  }
  return { ctx, numbers };
}

/** Build chat messages for one line. Returns { messages, numbers, speaker } or { error }. */
export function buildPrompt(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) return { error: "body" };
  if (!Object.hasOwn(KINDS, body.kind)) return { error: "kind" };
  const kind = KINDS[body.kind];
  const speaker = resolveSpeaker(body.speaker);
  if (!speaker || !kind.speakers.includes(speaker)) return { error: "speaker" };
  const read = readContext(body);
  if (read.error) return read;
  for (const need of kind.needs) if (read.ctx[need] === undefined) return { error: need };

  const p = SPEAKERS[speaker];
  const system = [
    "You write one line of dialogue for a character in Org Chart, a light-hearted",
    "workplace game set at Klods & Co., a brick maker in Jutland, Denmark.",
    `You are ${p.name}, the ${p.role}. ${p.persona}`,
    "Answer with exactly one short sentence in English, at most 20 words, spoken in character.",
    "No quotation marks, no speaker name, no emojis, no hashtags, no lists.",
    "Do not use any numbers except those given in the situation. Keep it friendly enough for a classroom.",
  ].join(" ");
  const mood = read.ctx.mood ? ` Your mood: ${read.ctx.mood}.` : "";
  const user = `Situation: ${kind.task(read.ctx)}${mood}`;
  return {
    speaker,
    numbers: read.numbers,
    messages: [{ role: "system", content: system }, { role: "user", content: user }],
  };
}
