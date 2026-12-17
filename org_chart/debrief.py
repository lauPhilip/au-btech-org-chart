"""The end-of-quarter debrief: what the quarter looked like, in numbers.

``summary`` turns a finished (or running) campaign into plain data for the
debrief screen and the printable report: one panel per lesson, each with the
numbers its chart needs, the metrics its sentence is chosen by, the sentence
itself and a text alternative for the chart. The numbers come from the log
``quarter_log.py`` keeps; a save from before the log falls back to the
campaign's history and marks the debrief as partial.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import product, product_debrief, readiness
from .debrief_words import choose, questions, times, type_word, words
from .relationships import load_pairs
from .types import Discipline, ProblemType

if TYPE_CHECKING:
    from .campaign import Campaign


def _encounters(camp: "Campaign") -> tuple[list[dict], bool]:
    """Every encounter in the log, or a stand-in built from the history."""
    book = camp.stats.get("quarter") or {}
    if book.get("encounters") or not camp.history:
        return list(book.get("encounters", [])), False
    return [{"mode": "problem", "id": h["problem"], "types": [h["type"]], "result": h["result"],
             "squad": [], "disc": {}, "strong": 0, "weak": 0, "even": 0, "risky": 0,
             "misfires": 0, "compliance": False, "governed": False, "pairs": [],
             "tired_starts": 0, "week": 0} for h in camp.history], True


def coverage(enc: list[dict]) -> dict:
    uses = {d.value: 0 for d in Discipline}
    for e in enc:
        for d, n in e.get("disc", {}).items():
            uses[d] = uses.get(d, 0) + n
    total = sum(uses.values())
    top = max(uses, key=lambda d: (uses[d], d)) if total else None
    missing = [Discipline(d).label for d, n in uses.items() if not n]
    m = {"moves": total, "used": sum(1 for n in uses.values() if n),
         "top": Discipline(top).label if top else "nobody",
         "top_share": round(100 * uses[top] / total) if total else 0,
         "missing": _join(missing) or "nobody",
         "strong": sum(e.get("strong", 0) for e in enc),
         "weak": sum(e.get("weak", 0) for e in enc),
         "even": sum(e.get("even", 0) for e in enc)}
    data = [{"id": d.value, "label": d.label, "uses": uses[d.value]} for d in Discipline]
    listed = ", ".join(f"{x['label']} {x['uses']}" for x in data)
    return {"data": data, "metrics": m, "list": listed}


def problems(camp: "Campaign", enc: list[dict]) -> dict:
    book = camp.stats.get("quarter") or {}
    dodges = [a["type"] for a in book.get("avoided", []) if not a.get("solved")]
    if not book.get("avoided") and camp.avoided:  # an older save
        dodges = list(camp.avoided)
    agm = next((e for e in enc if e["mode"] == "agm"), None)
    rows = []
    for t in ProblemType:
        fights = [e for e in enc if e["mode"] != "agm" and t.value in e["types"]]
        rows.append({"id": t.value, "label": t.label, "faced": len(fights),
                     "won": sum(1 for e in fights if e["result"] == "won"),
                     "dodged": dodges.count(t.value),
                     "agm": bool(agm and t.value in agm.get("rounds", [])),
                     "punished": bool(agm and t.value in agm.get("dodged_rounds", []))})
    top = max(rows, key=lambda r: (r["dodged"], r["id"]))
    punished = [type_word(r["id"]) for r in rows if r["punished"]]
    m = {"faced": sum(1 for r in rows if r["faced"]), "dodged": len(dodges),
         "top_dodged": type_word(top["id"]) if top["dodged"] else "nothing",
         "top_dodged_count": top["dodged"], "top_dodged_times": times(top["dodged"]),
         "agm_rounds": len(agm.get("rounds", [])) if agm else 0,
         "agm_dodged": len(punished), "agm_dodged_list": _join(punished) or "nothing",
         "faced_list": _join([r["label"] for r in rows if r["faced"]]) or "none",
         "dodged_list": _join([f"{r['label']} ({times(r['dodged'])})"
                               for r in rows if r["dodged"]]) or "nothing",
         "rounds_list": _join([ProblemType(t).label for t in agm.get("rounds", [])])
         if agm else "no AGM yet"}
    return {"data": rows, "metrics": m}


def readiness_line(camp: "Campaign") -> dict:
    book = camp.stats.get("quarter") or {}
    start = int(camp.spec.readiness["start"])
    points = [[0, start]] + [list(p) for p in book.get("readiness", [])]
    if len(points) == 1 and camp.readiness != start:  # an older save: start and now
        points.append([camp.week, camp.readiness])
    series: list[dict] = []  # in the order it happened, without repeats
    for week, value in points:
        point = {"week": int(week), "value": int(value)}
        if not series or series[-1] != point:
            series.append(point)
    values = [p[1] for p in points]
    marks = sorted(({"from": b["from"], "label": b["label"]}
                    for b in camp.spec.readiness["bands"] if b["from"]), key=lambda b: b["from"])
    m = {"start": start, "end": camp.readiness, "peak": max(values), "low": min(values),
         "gain": camp.readiness - start,
         "drops": sum(1 for a, b in zip(values, values[1:]) if b < a),
         "band": readiness.band(camp)["label"]}
    listed = ", ".join(f"week {p['week']} {p['value']}%" for p in series)
    return {"data": series, "marks": marks, "weeks": camp.spec.quarter_weeks,
            "metrics": m, "list": listed}


def governance(enc: list[dict]) -> dict:
    def part(gov: bool) -> tuple[int, int]:
        rows = [e for e in enc if e.get("governed") == gov]
        return sum(e.get("risky", 0) for e in rows), sum(e.get("misfires", 0) for e in rows)
    rw, mw = part(True)
    ro, mo = part(False)
    governed = sum(1 for e in enc if e.get("governed"))
    m = {"risky": rw + ro, "misfires": mw + mo, "risky_with": rw, "misfires_with": mw,
         "risky_without": ro, "misfires_without": mo, "governed": governed,
         "encounters": len(enc),
         "governed_share": round(100 * governed / len(enc)) if enc else 0}
    data = [{"id": "with", "label": "With governance", "risky": rw, "misfires": mw},
            {"id": "without", "label": "Without governance", "risky": ro, "misfires": mo}]
    return {"data": data, "metrics": m}


def rotation(camp: "Campaign", enc: list[dict]) -> dict:
    people = camp.spec.content.colleagues
    counts = {cid: 0 for cid in camp.roster}
    for e in enc:
        for cid in e.get("squad", []):
            counts[cid] = counts.get(cid, 0) + 1
    rows = sorted(({"id": c, "name": people[c].name, "discipline": people[c].discipline.value,
                    "encounters": n, "fatigue": int(camp.fatigue.get(c, 0))}
                   for c, n in counts.items() if c in people),
                  key=lambda r: (-r["encounters"], r["name"]))
    fought = [r for r in rows if r["encounters"]]
    top = fought[0] if fought else None
    peak = int(camp.stats.get("peak", 0))
    labels = camp.spec.fatigue["labels"]
    m = {"tired_starts": sum(e.get("tired_starts", 0) for e in enc)
         or int(camp.stats.get("tired_starts", 0)),
         "peak": peak, "peak_label": labels[max(int(k) for k in labels if int(k) <= peak)],
         "carried": top["name"] if top else "nobody",
         "carried_share": round(100 * top["encounters"] / len(enc)) if top and enc else 0,
         "fought": len(fought), "roster": len(camp.roster), "encounters": len(enc)}
    listed = ", ".join(f"{r['name']} {r['encounters']}" for r in rows)
    # How tired the most tired squad member was going into each encounter, the
    # moment tiredness costs morale (older logs only have the level after).
    trail = [{"week": e.get("week", 0), "fatigue": e.get("fatigue_in", e.get("fatigue", 0))}
             for e in enc]
    return {"data": rows, "trail": trail, "max": int(camp.spec.fatigue["max"]),
            "tired_at": int(camp.spec.fatigue["tired_at"]),
            "metrics": m, "list": listed}


def pairs(camp: "Campaign", enc: list[dict]) -> dict:
    known = load_pairs()
    seen: dict[str, dict] = {}
    for e in enc:
        for pid in e.get("pairs", []):
            if pid not in known:
                continue
            row = seen.setdefault(pid, {"id": pid, "name": known[pid].name,
                                        "kind": known[pid].kind, "times": 0, "wins": 0})
            row["times"] += 1
            row["wins"] += e["result"] == "won"
    if not seen:  # an older save only counted pairs
        for pid, n in (camp.stats.get("pairs") or {}).items():
            if pid in known:
                seen[pid] = {"id": pid, "name": known[pid].name, "kind": known[pid].kind,
                             "times": n, "wins": 0}
    rows = sorted(seen.values(), key=lambda r: (-r["wins"], -r["times"], r["name"]))
    top = next((r for r in rows if r["kind"] == "synergy"), rows[0] if rows else None)
    m = {"pairs": sum(r["times"] for r in rows),
         "top": top["name"] if top else "nobody", "top_times": times(top["times"]) if top else "",
         "top_wins": top["wins"] if top else 0,
         "synergy": sum(r["times"] for r in rows if r["kind"] == "synergy"),
         "friction": sum(r["times"] for r in rows if r["kind"] == "friction")}
    listed = ", ".join(f"{r['name']} ({r['kind']}, in {r['times']} encounter"
                       f"{'' if r['times'] == 1 else 's'}, {r['wins']} won)"
                       for r in rows) or "none"
    return {"data": rows, "metrics": m, "list": listed}


def summary(camp: "Campaign") -> dict:
    """Everything the debrief screen and the report show, as plain data."""
    enc, partial = _encounters(camp)
    panels = {"coverage": coverage(enc), "problems": problems(camp, enc),
              "readiness": readiness_line(camp), "governance": governance(enc),
              "rotation": rotation(camp, enc), "pairs": pairs(camp, enc)}
    if product.active(camp):  # the brief, qualities, features and decisions (product_debrief.py)
        panels["product"] = product_debrief.panel(camp)
    bank = words()["panels"]
    for key, panel in panels.items():
        fields = {**panel["metrics"], "list": panel.get("list", "")}
        panel.update(id=key, title=bank[key]["title"], sentence=choose(bank[key], fields),
                     alt=bank[key]["alt"].format(**fields))
        panel.pop("list", None)
    return {
        "seed": camp.seed, "result": camp.result, "partial": partial,
        "weeks": camp.week, "weeks_total": camp.spec.quarter_weeks,
        "heads": len(camp.heads_beaten), "heads_total": len(camp.spec.content.heads),
        "encounters": len([e for e in enc if e["mode"] != "agm"]),
        "won": sum(1 for e in enc if e["mode"] != "agm" and e["result"] == "won"),
        "recruits": len(camp.roster) - 1,
        "pitches": len((camp.stats.get("quarter") or {}).get("pitches", [])),
        "readiness": camp.readiness, "band": readiness.band(camp)["label"],
        "panels": [panels[k] for k in bank if k in panels],
        "questions": questions({k: p["metrics"] for k, p in panels.items()}),
    }


def _join(items: list[str]) -> str:
    items = list(items)
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"
