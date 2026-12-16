"""Org Chart: a turn-based company game about building cross-functional teams."""

from .battle import Battle, Colleague
from .content import load
from .types import CHART, Discipline, ProblemType, effectiveness

__all__ = ["Battle", "Colleague", "load", "CHART", "Discipline", "ProblemType",
           "effectiveness"]
__version__ = "0.1.0"
