"""What changes at run time between the C13 and C14 successors (#231).

C14 adds only the 20 Character Advancement rows, and no delivered code reads
them. This runs the delivered readers that touch the same records on the
superseded C13 successor (loaded natively) and on the selected C14 successor
and shows they answer the same:

* ``checks.proficiency_bonus`` for levels 1 to 20 (it reads the accepted
  "Level or CR" bands, which C14 does not change); C14's rows state the same
  twenty bonuses;
* ``sheet_legality.hit_point_rules`` (equal rules);
* every sheet and revision case of ``../../recording-c13/recert/`` through
  ``hit_point_failures`` and ``revision_failures``.

Read-only. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c14/recert/behaviour_matrix.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, ".")
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    CharacterAdvancementRowFact,
    DieSize,
)
from afterworlds.models.dnd5e_state import HitPoints  # noqa: E402
from afterworlds.pipeline.rpg.checks import proficiency_bonus  # noqa: E402
from afterworlds.pipeline.rpg.sheet_legality import (  # noqa: E402
    hit_point_failures,
    hit_point_rules,
    revision_failures,
)
from tests.pipeline.rpg.test_sheet_legality import (  # noqa: E402
    FIGHTER,
    FIXED,
    LEVEL_1,
    SORCERER,
    WIZARD,
    rolled,
    sheet,
)
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

OUT = Path(__file__).with_name("behaviour-matrix.json")
C13_FILE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
C13_PROJECTION = "9b87c94e-e818-5e4f-9e2a-04f0271c427f"
C14_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
KEY = ("character_creation.level_advancement", "character_advancement")

# The C13 matrix's sheet builders, reused unchanged (that file is not edited).
_spec = importlib.util.spec_from_file_location(
    "c13_matrix",
    Path(__file__).parents[2] / "recording-c13/recert/behaviour_matrix.py",
)
assert _spec and _spec.loader
c13 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c13)


def cases() -> tuple[dict[str, Any], dict[str, Any], Any]:
    """The C13 matrix's 27 sheets and revisions, built the same way."""
    F, W, S, build, frail = FIGHTER, WIZARD, SORCERER, c13.build, c13.frail
    level_1 = sheet(F, DieSize.D10, (LEVEL_1,), 11)
    sheets = {
        "fighter_1.maximum_11": level_1,
        "fighter_1.invented_maximum_99": sheet(F, DieSize.D10, (LEVEL_1,), 99),
        "fighter_1.no_evidence": sheet(F, DieSize.D10, None, 11, level=1),
        "fighter_3.rolled_7_then_fixed.maximum_26": sheet(
            F, DieSize.D10, (LEVEL_1, rolled(7), FIXED), 26
        ),
        "fighter_2.rolled_11_on_a_d10": sheet(
            F, DieSize.D10, (LEVEL_1, rolled(11)), 23
        ),
        "floor.rolled_1_modifier_-4.maximum_3": frail(rolled(1), 3),
        "floor.rolled_1_modifier_-4.maximum_2": frail(rolled(1), 2),
        "floor.fixed_4_modifier_-4.maximum_3": frail(FIXED, 3),
        "floor.fixed_4_modifier_-4.maximum_2": frail(FIXED, 2),
        "multiclass.fighter_1_wizard_1.maximum_16": build((F, W), 16),
        "multiclass.wizard_1_fighter_1.maximum_14": build((W, F), 14),
        "dwarven_toughness.fighter_1.maximum_12": build((F,), 12, c13.DWARF),
        "dwarven_toughness.fighter_1.omitted_maximum_11": build((F,), 11, c13.DWARF),
        "dwarven_toughness.level_5_mixed.maximum_40": build(
            (F, W, F, W, F), 40, c13.DWARF
        ),
        **{
            f"draconic_resilience.sorcerer_{n}.maximum_{7 + 5 * (n - 1) + add}": build(
                (S,) * n, 7 + 5 * (n - 1) + add
            )
            for n, add in zip(range(1, 7), (0, 0, 3, 4, 5, 6), strict=True)
        },
        "draconic_resilience.sorcerer_3.omitted_maximum_17": build((S,) * 3, 17),
        "draconic_resilience.sorcerer_3_fighter_2_sorcerer_4.maximum_40": build(
            (S, S, S, F, F, S), 40
        ),
        "draconic_resilience.sorcerer_2_fighter_3.maximum_33": build(
            (S, S, F, F, F), 33
        ),
    }
    revisions = {
        "advance.fighter_1_to_2_fixed.maximum_18": sheet(
            F, DieSize.D10, (LEVEL_1, FIXED), 18
        ),
        "advance.fighter_1_to_2_fixed.invented_maximum_30": sheet(
            F, DieSize.D10, (LEVEL_1, FIXED), 30
        ),
        "repair.maximum_changed_to_99": level_1.model_copy(
            update={"hit_points": HitPoints(current=11, maximum=99, temporary=0)}
        ),
        "unrelated.heroic_inspiration": level_1.model_copy(
            update={"heroic_inspiration": True}
        ),
    }
    return sheets, revisions, level_1


def rows(index: Any) -> dict[int, list[int]]:
    component = index.component(*KEY)
    facts = [f.fact for f in (component.facts if component else ())]
    return {
        f.level: [f.experience_points, f.proficiency_bonus]
        for f in facts
        if isinstance(f, CharacterAdvancementRowFact)
    }


def main() -> None:
    sides = {"c13": index_for(load_accepted_inputs(C13_FILE)), "c14": real_index()}
    sheets, revisions, level_1 = cases()
    out = c13.outcome
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "character_advancement_rows": {
            k: {str(lv): v for lv, v in sorted(rows(i).items())}
            for k, i in sides.items()
        },
        "proficiency_bonus_levels_1_to_20": {
            k: [proficiency_bonus(i, lv) for lv in range(1, 21)]
            for k, i in sides.items()
        },
        "hit_point_rules_equal": hit_point_rules(sides["c13"])
        == hit_point_rules(sides["c14"]),
        "sheet": {
            name: {k: out(hit_point_failures(i, state)) for k, i in sides.items()}
            for name, state in sheets.items()
        },
        "revision_of_fighter_1_maximum_11": {
            name: {
                k: out(revision_failures(i, level_1, proposed))
                for k, i in sides.items()
            }
            for name, proposed in revisions.items()
        },
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    pb = evidence["proficiency_bonus_levels_1_to_20"]
    print("proficiency bonus 1-20: C13", pb["c13"], "| C14", pb["c14"])
    for section in ("sheet", "revision_of_fighter_1_maximum_11"):
        for name, row in evidence[section].items():
            print(f"{name}: C13 {row['c13']} | C14 {row['c14']}")

    assert evidence["bindings"] == {"c13": C13_PROJECTION, "c14": C14_PROJECTION}
    adv = evidence["character_advancement_rows"]
    assert adv["c13"] == {} and len(adv["c14"]) == 20
    assert pb["c13"] == pb["c14"] == [adv["c14"][str(lv)][1] for lv in range(1, 21)]
    assert evidence["hit_point_rules_equal"]
    for section in ("sheet", "revision_of_fighter_1_maximum_11"):
        for name, row in evidence[section].items():
            assert row["c13"] == row["c14"], (name, row)
    assert (
        len(evidence["sheet"]) + len(evidence["revision_of_fighter_1_maximum_11"]) == 27
    )


if __name__ == "__main__":
    main()
