"""Read-only C27 dry run: the two vector-specific scopes the existing tests do not answer.

1. Does setup offer the Monk's Unarmored Defense as a base AC choice, and with it
   recorded what does an AC read give at Monk 1 and Monk 3 (the vector's totals)?
2. Does Remarkable Athlete's executed Initiative reach the Fighter vector (Champion 3,
   holding Alert)? (Athletics under Tactical Mind: test_champion_c24.py:302.)

Builder sheets from tests/services/dnd5e_state/builders.py; no route, database or
writer. Writes only listed_probe.json beside this file. Run from the repository root:
    python -I review-15d-m2/preparation/builds/probe_listed.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "venv/Lib/site-packages")]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(ROOT / "src"), afterworlds.__file__

from afterworlds.ingestion.mechanical.representation import DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import FeatSelection, GrantSource  # noqa: E402
from afterworlds.pipeline.rpg import checks, defense  # noqa: E402
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, Operation, certify  # noqa: E402
from afterworlds.services.dnd5e_state import validation  # noqa: E402
from tests.rpg_characters import srd_character  # noqa: E402
from tests.services.dnd5e_state.builders import legal_character, real_index, with_totals  # noqa: E402

# The Monk vector's level 1 totals (base plus the Sage's +2 Wis, +1 Con).
MONK_TOTALS = {"strength": 12, "dexterity": 15, "constitution": 14, "intelligence": 10, "wisdom": 16, "charisma": 8}


def outcome(fn):  # type: ignore[no-untyped-def]
    try:
        return fn()
    except AdjudicationRefusal as refusal:
        return f"refused ({refusal.kind.value}): {refusal.detail[:200]}"


def monk(index, level: int, recorded: bool):  # type: ignore[no-untyped-def]
    sub = "classes.monk.warrior_of_the_open_hand" if level >= 3 else None
    state = legal_character(index, "classes.monk", level, subclass=sub, hit_die=DieSize.D8)
    state = with_totals(state, **MONK_TOTALS)  # the builder's Sage increase stays recorded
    offers = validation.base_armor_class_options(index, state)
    if recorded:
        state = state.model_copy(update={"base_armor_class": validation.base_armor_class_of("monk_unarmored_defense")})

    def read() -> object:
        ac = defense.armor_class(srd_character(state, index=index))
        return {"value": ac.value, "source": ac.source}

    return {"offered": list(offers), "ac": outcome(read)}


def fighter(index):  # type: ignore[no-untyped-def]
    state = legal_character(index, "classes.fighter", 3, subclass="classes.fighter.champion", hit_die=DieSize.D10)
    alert = FeatSelection(feat_record_key="feats.alert",
                          source=GrantSource(record_key="character_origins.criminal", component_key="feat"))
    with_alert = state.model_copy(update={"feats": (*(state.feats or ()), alert)})

    def initiative(s):  # type: ignore[no-untyped-def]
        def run() -> object:
            p = checks.initiative_check(srd_character(s, index=index), certify(Operation.INITIATIVE, index))
            return {"expression": p.expression, "advantage": list(p.advantage_sources)}
        return outcome(run)

    return {"initiative_builder_feats": initiative(state), "initiative_with_alert": initiative(with_alert)}


def main() -> None:
    index = real_index()
    out = {"projection": str(index.binding.mechanical_projection_uuid),
           "monk_1_default_recorded": monk(index, 1, False), "monk_1_unarmored_recorded": monk(index, 1, True),
           "monk_3_unarmored_recorded": monk(index, 3, True), "champion_3": fighter(index)}
    text = json.dumps(out, indent=1, default=str)
    (HERE / "listed_probe.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
