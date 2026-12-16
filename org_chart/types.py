"""Disciplines, problem types and the type chart.

The chart is the lesson of the game: no discipline beats every problem, so a
squad that covers the chart beats four stars from one department.
"""

from __future__ import annotations

from enum import Enum


class Discipline(str, Enum):
    ENGINEERING = "engineering"
    SALES = "sales"
    FINANCE = "finance"
    COMPLIANCE = "compliance"
    OPERATIONS = "operations"
    PEOPLE = "people"
    DATA_AI = "data_ai"

    @property
    def label(self) -> str:
        return DISCIPLINE_LABELS[self]


class ProblemType(str, Enum):
    AUDIT = "audit"
    TECH_DEBT = "tech_debt"
    RIVAL_PITCH = "rival_pitch"
    BUDGET_FREEZE = "budget_freeze"
    SUPPLY_CRISIS = "supply_crisis"
    BURNOUT_WAVE = "burnout_wave"
    SHADOW_AI = "shadow_ai"

    @property
    def label(self) -> str:
        return PROBLEM_LABELS[self]


DISCIPLINE_LABELS = {
    Discipline.ENGINEERING: "Engineering",
    Discipline.SALES: "Sales",
    Discipline.FINANCE: "Finance",
    Discipline.COMPLIANCE: "Compliance",
    Discipline.OPERATIONS: "Operations",
    Discipline.PEOPLE: "People",
    Discipline.DATA_AI: "Data & AI",
}

PROBLEM_LABELS = {
    ProblemType.AUDIT: "Audit",
    ProblemType.TECH_DEBT: "Tech debt",
    ProblemType.RIVAL_PITCH: "Rival pitch",
    ProblemType.BUDGET_FREEZE: "Budget freeze",
    ProblemType.SUPPLY_CRISIS: "Supply crisis",
    ProblemType.BURNOUT_WAVE: "Burnout wave",
    ProblemType.SHADOW_AI: "Shadow AI",
}

STRONG = 2.0
NEUTRAL = 1.0
WEAK = 0.5

D, P = Discipline, ProblemType

# Only the cells that differ from neutral. Matches the concept book.
_CELLS: dict[Discipline, dict[ProblemType, float]] = {
    D.ENGINEERING: {P.TECH_DEBT: STRONG, P.RIVAL_PITCH: WEAK},
    D.SALES: {P.AUDIT: WEAK, P.RIVAL_PITCH: STRONG},
    D.FINANCE: {P.TECH_DEBT: WEAK, P.RIVAL_PITCH: STRONG, P.BUDGET_FREEZE: STRONG, P.BURNOUT_WAVE: WEAK},
    D.COMPLIANCE: {P.AUDIT: STRONG, P.RIVAL_PITCH: WEAK, P.SHADOW_AI: STRONG},
    D.OPERATIONS: {P.SUPPLY_CRISIS: STRONG, P.BURNOUT_WAVE: WEAK},
    D.PEOPLE: {P.BUDGET_FREEZE: WEAK, P.BURNOUT_WAVE: STRONG, P.SHADOW_AI: STRONG},
    D.DATA_AI: {P.AUDIT: WEAK, P.TECH_DEBT: STRONG, P.SUPPLY_CRISIS: STRONG, P.SHADOW_AI: WEAK},
}

CHART: dict[Discipline, dict[ProblemType, float]] = {
    d: {p: _CELLS[d].get(p, NEUTRAL) for p in ProblemType} for d in Discipline
}


def effectiveness(discipline: Discipline, problem: ProblemType) -> float:
    """How well a move of ``discipline`` works against a ``problem`` type."""
    return CHART[discipline][problem]


def vulnerability(discipline: Discipline, problem: ProblemType) -> float:
    """How hard a problem hits back at a colleague of ``discipline``.

    A colleague whose moves are weak against a problem also takes 50% more
    morale damage from it, so an audit drains Sales and Data & AI fastest.
    """
    return 1.5 if CHART[discipline][problem] == WEAK else 1.0
