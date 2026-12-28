"""Read-only probe: level-5 advancement from a level-4 sheet with the level-3
subclass and the level-4 feat unmade, and the full refusal text of every
species-neutral class level 2-5. Prints text; writes nothing.

Run from the repository root:
    python review-15d-m2/preparation/progression/probe_chronology.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(ROOT / "src")

from afterworlds.ingestion.mechanical.representation import DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import OriginSelection  # noqa: E402
from afterworlds.pipeline.rpg import advancement, feat_legality  # noqa: E402
from afterworlds.services.dnd5e_state.validation import character_readiness  # noqa: E402
from tests.services.dnd5e_state.builders import legal_character, real_index  # noqa: E402

DIES = {
    "classes.barbarian": DieSize.D12, "classes.fighter": DieSize.D10,
    "classes.monk": DieSize.D8, "classes.paladin": DieSize.D10,
    "classes.ranger": DieSize.D10, "classes.rogue": DieSize.D8,
}
SUBS = {"classes.fighter": "classes.fighter.champion", "classes.rogue": "classes.rogue.thief"}
HUMAN = OriginSelection(record_key="character_origins.human")


def human(state):  # type: ignore[no-untyped-def]
    return state.model_copy(update={"species": HUMAN})


def main() -> None:
    index = real_index()
    for cls, sub in SUBS.items():
        for chosen in (None, sub):
            state = human(legal_character(index, cls, 4, subclass=chosen, hit_die=DIES[cls]))
            print(f"{cls} 4->5 subclass={chosen}: {advancement.gain_refusal(index, state, cls)}")
            print("  readiness:", [f"{f.code.value} {f.path}" for f in character_readiness(index, state)])
            print("  setup eligibility:", [f"{f.code.value} {f.path}: {f.detail[:90]}" for f in advancement.eligibility_failures(index, state)])
            print("  open feat choices:", [str(c.source) for c in feat_legality.choices(index, state)])
    for cls, die in DIES.items():
        for level in range(2, 6):
            state = human(legal_character(index, cls, level - 1, hit_die=die))
            print(f"{cls} {level - 1}->{level}: {advancement.gain_refusal(index, state, cls)}")


if __name__ == "__main__":
    main()
