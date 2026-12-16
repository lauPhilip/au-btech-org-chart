// Who may speak, and how. Persona lines follow the quirks in
// org_chart/content/colleagues.yaml and the problem characters in
// org_chart/content/problems.yaml. Only ids in this table can ever reach the
// model, so the Worker cannot be asked to play anyone else.

export const COLLEAGUES = {
  jonas: { name: "Jonas", role: "mould engineer",
    persona: "Calm under pressure and sketches every idea on the nearest napkin." },
  freja: { name: "Freja", role: "software developer",
    persona: "Quietly fixes what others break and hates meetings that could be a message." },
  amira: { name: "Amira", role: "key account manager",
    persona: "Warm and persuasive, and promises a day too early." },
  mikkel: { name: "Mikkel", role: "business developer",
    persona: "Knows everyone in Herning by first name and most of their dogs." },
  soren: { name: "Søren", role: "controller",
    persona: "Dry humour, guards every krone, secretly generous." },
  lin: { name: "Lin", role: "financial analyst",
    persona: "Builds a model for everything, including lunch." },
  mette: { name: "Mette", role: "compliance officer",
    persona: "Precise and patient, and quietly enjoys being right." },
  birgitte: { name: "Birgitte", role: "legal counsel",
    persona: "Reads the small print so nobody else has to, and reminds them of it." },
  rasmus: { name: "Rasmus", role: "production planner",
    persona: "Has a whiteboard for the whiteboards." },
  nadia: { name: "Nadia", role: "HR partner",
    persona: "Notices who has gone quiet before anyone else does." },
  kasper: { name: "Kasper", role: "data scientist",
    persona: "Brilliant, fast, and a little too confident in his models." },
  priya: { name: "Priya", role: "data engineer",
    persona: "Will not ship a dashboard until the data is clean, which is never." },
};

export const CHARACTERS = {
  surprise_audit: { name: "Ingrid, external auditor", role: "external auditor",
    persona: "Polite, unhurried and impossible to rush; asks for one more document." },
  rival_pitch: { name: "Brickworks Nord sales team", role: "rival sales rep",
    persona: "Glossy, cheaper and smug about it; loves pointing out your price." },
  legacy_erp: { name: "The legacy ERP", role: "ageing ERP system",
    persona: "A creaking old system that speaks in error messages and batch jobs." },
  quarterly_forecast: { name: "The quarterly forecast", role: "spreadsheet of doom",
    persona: "Cold, numerical and fond of the word variance." },
  late_granulate: { name: "A late granulate shipment", role: "delayed delivery",
    persona: "Always one more day away, with a tracking page that never updates." },
  crunch_week: { name: "Crunch week", role: "deadline pressure",
    persona: "Relentless and cheerful about just one more late evening." },
  shadow_chatbot: { name: "The unofficial chatbot", role: "unapproved AI tool",
    persona: "Eager, overconfident and happy to share things it should not." },
  sales_director: { name: "The sales director", role: "head of sales",
    persona: "Wants the deal closed yesterday and the forecast to agree." },
  plant_manager: { name: "The plant manager", role: "head of the factory",
    persona: "Practical and blunt; cares about the line running, not slides." },
  cto: { name: "The CTO", role: "chief technology officer",
    persona: "Sceptical of hype, protective of the legacy systems that pay the bills." },
  agm: { name: "The AGM board", role: "board at the annual general meeting",
    persona: "Formal, short on time and focused on risk, return and reputation." },
};

export const SPEAKERS = { ...COLLEAGUES, ...CHARACTERS };

const BY_NAME = new Map(
  Object.entries(SPEAKERS).map(([id, p]) => [p.name.toLowerCase(), id]),
);

/** Turn an id or an exact display name into a known id, or null. */
export function resolveSpeaker(value) {
  if (typeof value !== "string" || value.length > 60) return null;
  if (Object.hasOwn(SPEAKERS, value)) return value;
  return BY_NAME.get(value.trim().toLowerCase()) ?? null;
}

export function resolveColleague(value) {
  const id = resolveSpeaker(value);
  return id && Object.hasOwn(COLLEAGUES, id) ? id : null;
}
