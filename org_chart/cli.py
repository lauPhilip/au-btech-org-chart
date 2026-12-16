"""Play one encounter in the terminal.

    org-chart                       # the surprise audit
    org-chart --problem crunch_week --seed 7
    org-chart --head cto --squad mette:6 kasper:6 nadia:5 jonas:5
"""

from __future__ import annotations

import argparse

from .battle import Battle
from .content import load
from .lines import lines

DEFAULT_SQUAD = ["mette:9", "kasper:6", "soren:5", "amira:5"]


def parse_squad(items: list[str]) -> list[tuple[str, int]]:
    squad = []
    for item in items:
        cid, _, level = item.partition(":")
        squad.append((cid, int(level or 5)))
    return squad


def status(b: Battle) -> str:
    rows = [f"\n{b.problem.name} [{b.problem.type.label}]  scepticism {b.scepticism}"]
    for i, c in enumerate(b.squad):
        mark = ">" if i == b.active else " "
        flags = " burnout" * c.burnout + f" out {c.out_turns}" * bool(c.out_turns)
        rows.append(f"{mark} {i + 1}. {c.name:<9} {c.discipline.label:<11}"
                    f" lvl {c.level:<2} morale {c.morale:>3}{flags}")
    return "\n".join(rows)


def prompt(b: Battle) -> dict:
    moves = b.available_moves()
    print("Moves: " + "  ".join(f"[{chr(97 + i)}] {m.name} ({m.discipline.label})"
                                for i, m in enumerate(moves)))
    print("Swap:  type a squad number")
    while True:
        choice = input("> ").strip().lower()
        if choice.isdigit() and b.can_swap_to(int(choice) - 1):
            return {"swap": int(choice) - 1}
        if len(choice) == 1 and 0 <= ord(choice) - 97 < len(moves):
            return {"move": moves[ord(choice) - 97].id}
        print("Pick a move letter or the number of a colleague who can step in.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Org Chart: one encounter")
    parser.add_argument("--problem", default="surprise_audit")
    parser.add_argument("--head", help="fight a department head instead")
    parser.add_argument("--squad", nargs="+", default=DEFAULT_SQUAD,
                        help="colleague ids with levels, e.g. mette:9")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)

    content = load()
    phases = list(content.heads[args.head].phases) if args.head else args.problem
    battle = Battle.start(content, parse_squad(args.squad), phases, args.seed)
    while not battle.result:
        print(status(battle))
        for text in lines(battle.act(**prompt(battle))):
            print("  " + text)
    print("\nYou won." if battle.result == "won" else "\nBack to the drawing board.")


if __name__ == "__main__":
    main()
