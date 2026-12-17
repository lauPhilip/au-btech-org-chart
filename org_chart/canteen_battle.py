"""What the canteen carries into the next encounter.

A friction pair who shared a lunch table (or a game of table football) has a
flag in ``camp.training["canteen"]["pairs"]``: "eased" softens their friction
in the next encounter they share, "worse" sharpens it, by the factors in
``canteen.yaml``. A coffee machine left broken makes the squad start this
week's encounter a little grumpy. ``prepare`` runs when the campaign starts an
encounter and adds an opening line for each; ``restore`` puts the scaled
pairs back on a battle loaded from a save (it reads the opening lines).
Nothing here rolls dice.
"""

from __future__ import annotations

from dataclasses import replace

from .canteen import rules, say, state
from .relationships import Bond

KINDS = {"pair_softened", "pair_sharpened", "coffee_grumpy"}
# Multipliers (1 means no effect) and plain numbers (0 means none) among the effects.
MULTIPLIERS = ("misfire", "undercut")
NUMBERS = ("power", "start_morale", "regen")


def scaled(effects: dict, factor: float) -> dict:
    """A pair's effects with their strength times ``factor``."""
    out = dict(effects)
    for key in MULTIPLIERS:
        if key in out:
            out[key] = 1 + (float(out[key]) - 1) * factor
    for key in NUMBERS:
        if key in out:
            out[key] = round(float(out[key]) * factor, 3) if key == "power" else round(int(out[key]) * factor)
    return out


def _rescale(battle, pid: str, factor: float) -> Bond | None:
    for i, bond in enumerate(battle.bonds):
        if bond.pair.id == pid:
            pair = replace(bond.pair, effects=scaled(bond.pair.effects, factor))
            battle.bonds[i] = Bond(pair, bond.people)
            return bond
    return None


def prepare(camp, battle) -> list[dict]:
    """Apply the canteen's flags to a battle that is just starting."""
    st, f, events = state(camp), rules()["friction"], []
    pairs = st.get("pairs") or {}
    for pid, rec in list(pairs.items()):
        if camp.week > int(rec["week"]) + int(f["lasts"]):
            del pairs[pid]  # waited too long for an encounter with both
            continue
        factor = float(f["eased"] if rec["how"] == "eased" else f["worse"])
        old = _rescale(battle, pid, factor)
        if not old:
            continue
        lost = int(old.pair.effects.get("start_morale", 0))
        if lost:  # the start-of-encounter morale was already taken: adjust it
            for c in battle.squad:
                if c.spec.id in old.people:
                    c.change_morale(round(lost * factor) - lost)
        names = [battle.content.colleagues[m].name for m in old.pair.members]
        kind = "pair_softened" if rec["how"] == "eased" else "pair_sharpened"
        events.append(say(kind, pair=pid, factor=factor, a=names[0], b=names[1]))
        del pairs[pid]
    if st.get("grumpy") == camp.week:
        amount = int(rules()["coffee"]["leave"]["morale"])
        for c in battle.squad:
            c.change_morale(amount)
        events.append(say("coffee_grumpy", amount=abs(amount)))
        st["grumpy"] = -1
    battle.opening += events
    battle.log += events
    return events


def restore(battle) -> None:
    """Scale the pairs again on a battle loaded from a save (morale is saved)."""
    for e in battle.opening:
        if e["kind"] in ("pair_softened", "pair_sharpened"):
            _rescale(battle, e["pair"], float(e["factor"]))
