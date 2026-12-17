// "Download my quarter": the plain-text (Markdown) report and the file download.
// Everything happens in the browser; nothing is sent anywhere. The pure
// functions here are tested in web/test/feel.test.mjs.

/** One line on how the quarter ended. */
export function outcome(report) {
  if (report.result === "won") return "The board signed off: the product went to the spring trade fair.";
  if (report.result === "lost") return "The board was not convinced: the product missed the fair.";
  return "The quarter is still running: the AGM has not happened yet.";
}

/** The date as students write it, for example "17 December 2026". */
export function longDate(date = new Date()) {
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

/** The headline numbers, as [label, value] pairs, for the screen, print and text. */
export function facts(r) {
  return [
    ["Product readiness", `${r.readiness}% (${r.band})`],
    ["Department heads won over", `${r.heads} of ${r.heads_total}`],
    ["Weeks used", `${r.weeks} of ${r.weeks_total}`],
    ["Encounters won", `${r.won} of ${r.encounters}`],
    ["Colleagues recruited", `${r.recruits} (${r.pitches} pitches)`],
  ];
}

/** The whole quarter as Markdown, to attach to an assignment. */
export function markdown(report, { name = "", date = longDate() } = {}) {
  const out = ["# Org Chart: my quarter at Klods & Co.", ""];
  if (name.trim()) out.push(`Name: ${name.trim()}  `);
  out.push(`Date: ${date}  `, `Seed: ${report.seed}  `, `Outcome: ${outcome(report)}`, "");
  for (const [k, v] of facts(report)) out.push(`- ${k}: ${v}`);
  if (report.partial) {
    out.push("", "This quarter was saved before the debrief existed, so some charts are incomplete.");
  }
  for (const p of report.panels) {
    out.push("", `## ${p.title}`, "", p.sentence, "", `The numbers: ${p.alt}`);
  }
  out.push("", "## Questions to reflect on", "");
  report.questions.forEach((q, i) => out.push(`${i + 1}. ${q}`, "", "   Your answer:", ""));
  out.push("Made with Org Chart, a teaching game from Aarhus University, BTECH.", "");
  return out.join("\n");
}

/** A file name for the downloads, for example "org-chart-quarter-seed-1.md". */
export function fileName(report, ext = "md") {
  return `org-chart-quarter-seed-${report.seed}.${ext}`;
}

/** Save text as a file on the student's device. */
export function download(text, name, type = "text/markdown") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
