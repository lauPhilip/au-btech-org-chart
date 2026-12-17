"""Read-only views of a campaign session for the browser.

``play.py`` owns the session and its actions; this module only turns the
campaign, the roaming world and the notebook into plain data for the screens.
"""

from __future__ import annotations

from org_chart import approach as approach_rules
from org_chart import fatigue, personalities, readiness
from org_chart.campaign_lines import PITCH_WORDS, debrief
from org_chart.pitches import options as pitch_lines
from org_chart.debrief import summary as quarter_report
from org_chart.relationships import load_pairs
from org_chart.content import RANK_LEVELS
from org_chart.types import CHART, STRONG, Discipline, ProblemType
from org_chart.world_lines import line as world_line

# World events a colleague can say out loud in a speech bubble on the map.
BUBBLE_KINDS = {"noticed", "met", "appeared", "seeking"}


def _disc(d) -> dict:
    return {"id": d.value, "label": d.label}


def _type(t) -> dict:
    return {"id": t.value, "label": t.label}


def colleague(camp, cid: str) -> dict:
    s = camp.spec.content.colleagues[cid]
    return {"id": cid, "name": s.name, "role": s.role, "quirk": s.quirk,
            "portrait": s.portrait, "discipline": _disc(s.discipline)}


def catalog(camp_spec, site) -> dict:
    """What the title screen and the map need once: starters, rooms, labels."""
    c = camp_spec.content
    rooms = []
    for rid, r in site.rooms.items():
        opens = camp_spec.rooms[rid].opens if rid in camp_spec.rooms else "start"
        rooms.append({"id": rid, "name": r.name, "scene": r.scene_at("morning"),
                      "opens": opens,
                      "opens_name": c.heads[opens].name if opens in c.heads else ""})
    return {
        "starters": [colleague_spec(c, cid) for cid in camp_spec.starters],
        "rooms": rooms,
        "weeks": camp_spec.quarter_weeks,
        "heads": [{"id": h.id, "name": h.name, "portrait": h.portrait,
                   "room": camp_spec.head_rooms[h.id]} for h in c.heads.values()],
        "disciplines": [_disc(d) for d in Discipline],
        "types": [_type(t) for t in ProblemType],
    }


def colleague_spec(content, cid: str) -> dict:
    s = content.colleagues[cid]
    return {"id": cid, "name": s.name, "role": s.role, "quirk": s.quirk,
            "portrait": s.portrait, "discipline": _disc(s.discipline),
            "moves": {r: content.moves[m].name for r, m in s.moves.items()},
            # The problem types this colleague's discipline hits hard, from the type chart.
            "strong": [_type(t) for t in ProblemType if CHART[s.discipline][t] >= STRONG]}


def header(s) -> dict:
    camp, world = s.camp, s.world
    return {
        "week": min(camp.week + 1, camp.spec.quarter_weeks), "weeks": camp.spec.quarter_weeks,
        "left": camp.weeks_left, "heads": len(camp.heads_beaten),
        "heads_total": len(camp.spec.content.heads),
        "day": world.site.days[world.day], "slot": world.slot_name,
        "squad": [colleague(camp, cid) | {"level": camp.level(cid), "tired": tiredness(camp, cid)["tired"]}
                  for cid in camp.squad],
        "agm_due": not camp.weeks_left and not camp.result,
        "agm_open": camp.spec.agm_room in camp.unlocked,
        "readiness": ready(camp),
    }


def ready(camp) -> dict:
    """The product's readiness for the fair, for the header meter."""
    band = readiness.band(camp)
    bands = [b["from"] for b in camp.spec.readiness["bands"]]
    return {"value": camp.readiness, "label": band["label"], "meaning": band["meaning"],
            "marks": [b for b in bands if b]}


def site_map(s) -> list[dict]:
    """Every room at a glance: open or not, who is there, what waits there."""
    camp, world = s.camp, s.world
    rooms = []
    for rid in world.site.rooms:
        spec = camp.spec.rooms.get(rid)
        people = [colleague(camp, c) | {"recruited": c in camp.roster, "mood": world.moods[c]}
                  for c in world.who_is_in(rid) if c in world.site.routines]
        visiting = [r for r in world.who_is_in(rid) if r in world.site.roamers]
        roamers = [world.site.roamers[r].name for r in visiting]
        problems = [p for p in camp.problems_here(rid) if not _won(camp, p)] if spec else []
        heads = [camp.spec.content.heads[h].name for h, r in camp.spec.head_rooms.items()
                 if r == rid and h not in camp.heads_beaten]
        rooms.append({"id": rid, "open": not spec or rid in camp.unlocked,
                      "here": rid == s.here, "people": people, "visitors": roamers,
                      "problems": [camp.spec.content.problems[p].name for p in problems],
                      "heads": heads, "agm": rid == camp.spec.agm_room,
                      # Ids and pictures for the walkable map.
                      "problem_ids": problems,
                      "head_ids": [h for h, r in camp.spec.head_rooms.items()
                                   if r == rid and h not in camp.heads_beaten],
                      "roamers": [{"id": r, "name": world.site.roamers[r].name,
                                   "portrait": world.site.roamers[r].portrait,
                                   "problem": world.site.roamers[r].problem}
                                  for r in visiting]})
    return rooms


def _why_not(camp, cid: str) -> str:
    name = camp._name(cid)
    if cid in camp.roster:
        return "On your team"
    room = camp.spec.colleague_rooms[cid]
    if room not in camp.unlocked:
        head = camp.spec.content.heads[camp.spec.rooms[room].opens].name
        head = "the " + head[4:] if head.startswith("The ") else head
        return f"{name}'s team in the {camp.spec.rooms[room].name.lower()} opens after {head}"
    if camp.not_now.get(cid, 0) > camp.week:
        return f"Said not now. Ask again in week {camp.not_now[cid] + 1}"
    return ""


def _won(camp, pid: str) -> bool:
    return any(h["problem"] == pid and h["result"] == "won" for h in camp.history)


def _problem(camp, pid: str) -> dict:
    p = camp.spec.content.problems[pid]
    return {"id": pid, "name": p.name, "type": _type(p.type), "portrait": p.portrait,
            "solved": _won(camp, pid)}


def room(s, rid: str) -> dict:
    """Everything the room screen shows: who is here, the problem, the head."""
    camp, world = s.camp, s.world
    seen = world.encounter(rid)
    spec = camp.spec.rooms.get(rid)
    people = []
    for p in seen["people"]:
        reason = _why_not(camp, p["id"])
        people.append(colleague(camp, p["id"]) | {
            "mood": p["mood"], "recruited": p["id"] in camp.roster,
            "chatty": p["recruit_bonus"] > 0, "can_talk": not reason and bool(camp.weeks_left),
            "known": s.extras.values.get(p["id"]),
            "note": reason})
    usual = [colleague(camp, c) for c, r in camp.spec.colleague_rooms.items()
             if r == rid and c not in camp.roster and c not in [p["id"] for p in people]]
    problems = [_problem(camp, pid) for pid in camp.problems_here(rid)] if spec else []
    roamer = None
    if seen["roamer"]:
        r = world.site.roamers[seen["roamer"]]
        roamer = {"id": r.id, "name": r.name, "portrait": r.portrait, "problem": r.problem}
        home = camp.spec.problem_rooms.get(r.problem)
        if home in camp.unlocked and r.problem not in camp.problems_here(rid):
            problems.append(_problem(camp, r.problem))
    heads = [{"id": h, "name": camp.spec.content.heads[h].name,
              "portrait": camp.spec.content.heads[h].portrait,
              "phases": [camp.spec.content.problems[p].name
                         for p in camp.spec.content.heads[h].phases]}
             for h, r in camp.spec.head_rooms.items()
             if r == rid and h not in camp.heads_beaten]
    return {"id": rid, "name": seen["name"], "scene": seen["scene"], "people": people,
            "usual": usual, "roamer": roamer, "problems": problems, "heads": heads,
            "agm": rid == camp.spec.agm_room, "lines": here_lines(s, seen["events"])}


def here_lines(s, events) -> list[str]:
    """The side panel's lines, made fresh from the world for the room shown, so
    they always name it. "You are now at ..." only right after walking in."""
    return [world_line(e) for e in events if e["kind"] != "walked_in" or s.arrived == e["room"]]


def say(event: dict) -> str:
    if event["kind"] in ("office_event", "office_event_over"):
        return event.get("text", "")
    return approach_rules.line(event) if event["kind"] in approach_rules.KINDS else world_line(event)


def bubbles(world_events) -> list[dict]:
    """Who says what on the map: the speaker's id and the written line."""
    out = [{"id": e["id"], "kind": e["kind"], "text": say(e)}
           for e in world_events if e["kind"] in BUBBLE_KINDS and e.get("id")]
    return [b for b in out if b["text"]][-4:]


def approach(s) -> dict:
    """Who may come over on the map, and who is looking for the player."""
    seeker = s.approach.seeker
    return {"ready": s.approach.ready(s.camp, s.world),
            "seeker": {"id": seeker["id"], "reason": seeker["reason"], "room": seeker["room"]}
            if seeker else None}


def talk(s) -> dict | None:
    camp = s.camp
    if not camp.talk:
        return None
    cid = camp.talk["who"]
    limit = camp.talk.get("limit", camp.spec.pitches)  # one fewer for someone Cold (trust.py)
    return colleague(camp, cid) | {
        "misses": camp.talk["misses"], "left": limit - camp.talk["misses"],
        "tried": list(s.tried), "said": list(s.said),
        "pitches": [p | {"words": PITCH_WORDS[p["value"]]} for p in pitch_lines(camp, cid, s.tried)]}


def _progress(camp, cid: str) -> dict:
    lvl, xp, levels = camp.level(cid), camp.roster[cid]["xp"], camp.spec.levels
    floor = camp.spec.xp_for(lvl)
    nxt = levels.get(lvl + 1)
    spec = camp.spec.content.colleagues[cid]
    rank = spec.rank_for(lvl)
    nxt_rank = next((r for r, at in RANK_LEVELS.items() if at > lvl), None)
    return {"level": lvl, "xp": xp, "from": floor, "to": nxt, "rank": rank.capitalize(),
            "next_rank": nxt_rank.capitalize() if nxt_rank else None,
            "next_rank_level": RANK_LEVELS.get(nxt_rank) if nxt_rank else None,
            "moves": [camp.spec.content.moves[m].name for m in spec.moves_at(lvl)]}


def tiredness(camp, cid: str) -> dict:
    pts = fatigue.points(camp, cid)
    lost = fatigue.penalty(camp, pts)
    note = (f"Starts encounters on {100 - lost} morale. Time on the bench helps."
            if lost else "Starts encounters on full morale.")
    return {"points": pts, "max": camp.spec.fatigue["max"],
            "label": fatigue.label(camp, pts), "tired": pts >= camp.spec.fatigue["tired_at"],
            "morale": 100 - lost, "note": note}


def pairs(camp) -> list[dict]:
    """Every pair that could form from the people on the team."""
    out = []
    for p in load_pairs().values():
        if all(m in camp.roster for m in p.members):
            out.append({"id": p.id, "name": p.name, "kind": p.kind, "members": list(p.members),
                        "partner": p.partner, "effect": p.effect})
    return out


def squad(s) -> dict:
    camp = s.camp
    roster = [colleague(camp, cid) | _progress(camp, cid) | {"in_squad": cid in camp.squad,
                                                            "fatigue": tiredness(camp, cid)}
              | personalities.card(camp, cid)  # traits, quirk and trust (docs/personalities.md)
              for cid in camp.roster]
    t = camp.spec.fatigue
    covered = sorted({camp.spec.content.colleagues[c].discipline.value for c in camp.squad})
    return {"roster": roster, "squad": list(camp.squad), "max": camp.spec.max_squad,
            "covered": covered, "notebook": notebook(s), "pairs": pairs(camp),
            "fatigue_help": f"Every encounter tires the squad. Each week on the bench takes "
                            f"{t['rest_per_week']} points off, and each point costs "
                            f"{t['morale_per_point']} starting morale."}


def notebook(s) -> dict:
    """The type chart as discovered so far: only cells seen in battle are filled."""
    cells = {}
    for key, value in s.notebook.items():
        d, t = key.split("|")
        if CHART[Discipline(d)][ProblemType(t)] == value:
            cells[key] = value
    return {"cells": cells, "found": len(cells), "total": len(Discipline) * len(ProblemType)}


def final(s) -> dict | None:
    camp = s.camp
    if not camp.result:
        return None
    won = sum(1 for h in camp.history if h["result"] == "won")
    return {"result": camp.result, "heads": len(camp.heads_beaten),
            "heads_total": len(camp.spec.content.heads), "weeks": camp.week,
            "weeks_total": camp.spec.quarter_weeks, "wins": won,
            "squad": [colleague(camp, c) | {"level": camp.level(c)} for c in camp.squad],
            "team": len(camp.roster), "readiness": ready(camp), "debrief": debrief(camp),
            "report": quarter_report(camp), "seed": camp.seed,
            "starter": next(iter(camp.roster), None)}  # the roster keeps join order
