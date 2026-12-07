"""What changes at run time for a character's Hit Point maximum (#231).

Runs the delivered check (``sheet_legality.hit_point_failures`` and
``revision_failures``, the functions setup, repair and advancement call) on
the superseded C12 successor, loaded natively, and on the selected C13
successor, for the same sheets, and writes what each returns: ``legal``, or
each failure's code, path and the value it names. Nothing is stood in: both
sides read the rules their own binding states.

Read-only. Run from the repository root with ``src`` first on ``PYTHONPATH``:

    PYTHONPATH=src python review-15d-m1/recording-c13/recert/behaviour_matrix.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, ".")
from afterworlds.ingestion.mechanical.representation import DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import (  # noqa: E402
    ClassLevel,
    Dnd5eCharacterState,
    HitPoints,
    OriginSelection,
)
from afterworlds.pipeline.rpg.sheet_legality import (  # noqa: E402
    hit_point_failures,
    hit_point_rules,
    revision_failures,
)
from tests.pipeline.rpg.c13_rules import c12_index  # noqa: E402
from tests.pipeline.rpg.test_sheet_legality import (  # noqa: E402
    DICE,
    DRACONIC,
    FIGHTER,
    FIXED,
    LEVEL_1,
    SORCERER,
    WIZARD,
    rolled,
    sheet,
)
from tests.services.dnd5e_state.builders import (  # noqa: E402
    complete_character,
    real_index,
)

OUT = Path(__file__).with_name("behaviour-matrix.json")
DWARF = "character_origins.dwarf"
NO_AUTHORITY = ["missing_authority hit_points.maximum"]


def build(
    history: tuple[str, ...], maximum: int, species: str | None = None
) -> Dnd5eCharacterState:
    """A character who gained *history*'s levels at the fixed amounts
    (Constitution 13), Draconic Sorcery as the Sorcerer's subclass."""
    update: dict[str, Any] = {
        "classes": tuple(
            ClassLevel(
                class_record_key=key,
                level=history.count(key),
                subclass_record_key=DRACONIC if key == SORCERER else None,
                hit_die=DICE[key],
            )
            for key in dict.fromkeys(history)
        ),
        "level_history": history,
    }
    if species is not None:
        update["species"] = OriginSelection(record_key=species)
    gains = (LEVEL_1, *(FIXED,) * (len(history) - 1))
    return sheet(history[0], DICE[history[0]], gains, maximum, level=1, **update)


def frail(gain: Any, maximum: int) -> Dnd5eCharacterState:
    """A level 2 Wizard with Constitution 3 (modifier -4)."""
    scores = complete_character(real_index(), WIZARD, 2).ability_scores
    assert scores is not None
    return sheet(
        WIZARD,
        DieSize.D6,
        (LEVEL_1, gain),
        maximum,
        ability_scores=scores.model_copy(update={"constitution": 3}),
    )


def outcome(failures: Any) -> list[str]:
    out = []
    for f in failures:
        named = f.detail.rsplit("; record ", 1)
        out.append(
            f"{f.code.value} {f.path}"
            + (f" (record {named[1]})" if len(named) == 2 else "")
        )
    return out or ["legal"]


def main() -> None:
    F, W, S = FIGHTER, WIZARD, SORCERER
    level_1 = sheet(F, DieSize.D10, (LEVEL_1,), 11)
    sheets: dict[str, Dnd5eCharacterState] = {
        "fighter_1.maximum_11": level_1,
        "fighter_1.invented_maximum_99": sheet(F, DieSize.D10, (LEVEL_1,), 99),
        "fighter_1.no_evidence": sheet(F, DieSize.D10, None, 11, level=1),
        "fighter_3.rolled_7_then_fixed.maximum_26": sheet(
            F, DieSize.D10, (LEVEL_1, rolled(7), FIXED), 26
        ),
        "fighter_2.rolled_11_on_a_d10": sheet(F, DieSize.D10, (LEVEL_1, rolled(11)), 23),
        "floor.rolled_1_modifier_-4.maximum_3": frail(rolled(1), 3),
        "floor.rolled_1_modifier_-4.maximum_2": frail(rolled(1), 2),
        "floor.fixed_4_modifier_-4.maximum_3": frail(FIXED, 3),
        "floor.fixed_4_modifier_-4.maximum_2": frail(FIXED, 2),
        "multiclass.fighter_1_wizard_1.maximum_16": build((F, W), 16),
        "multiclass.wizard_1_fighter_1.maximum_14": build((W, F), 14),
        "dwarven_toughness.fighter_1.maximum_12": build((F,), 12, DWARF),
        "dwarven_toughness.fighter_1.omitted_maximum_11": build((F,), 11, DWARF),
        "dwarven_toughness.level_5_mixed.maximum_40": build(
            (F, W, F, W, F), 40, DWARF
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
    sides = {"c12": c12_index(), "c13": real_index()}
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "states_hit_point_rules": {
            k: hit_point_rules(i) is not None for k, i in sides.items()
        },
        "sheet": {
            name: {k: outcome(hit_point_failures(i, state)) for k, i in sides.items()}
            for name, state in sheets.items()
        },
        "revision_of_fighter_1_maximum_11": {
            name: {
                k: outcome(revision_failures(i, level_1, proposed))
                for k, i in sides.items()
            }
            for name, proposed in revisions.items()
        },
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    for section in ("sheet", "revision_of_fighter_1_maximum_11"):
        for name, row in evidence[section].items():
            print(f"{name}: C12 {row['c12']} | C13 {row['c13']}")

    assert evidence["states_hit_point_rules"] == {"c12": False, "c13": True}
    judged = evidence["sheet"]
    # C12 judges nothing: every sheet is "not established".
    assert all(row["c12"] == NO_AUTHORITY for row in judged.values())
    illegal = {
        "fighter_1.invented_maximum_99": "inconsistent hit_points.maximum (record 11)",
        "fighter_1.no_evidence": "missing_state hit_point_gains",
        "fighter_2.rolled_11_on_a_d10": "bound_exceeded hit_point_gains[1]",
        "floor.rolled_1_modifier_-4.maximum_2": (
            "inconsistent hit_points.maximum (record 3)"
        ),
        "floor.fixed_4_modifier_-4.maximum_2": (
            "inconsistent hit_points.maximum (record 3)"
        ),
        "dwarven_toughness.fighter_1.omitted_maximum_11": (
            "inconsistent hit_points.maximum (record 12)"
        ),
        "draconic_resilience.sorcerer_3.omitted_maximum_17": (
            "inconsistent hit_points.maximum (record 20)"
        ),
    }
    for name, row in judged.items():
        assert row["c13"] == [illegal.get(name, "legal")], (name, row)
    revised = evidence["revision_of_fighter_1_maximum_11"]
    assert revised["unrelated.heroic_inspiration"] == {
        "c12": ["legal"],
        "c13": ["legal"],
    }
    for name in revisions:
        if name != "unrelated.heroic_inspiration":
            assert revised[name]["c12"] == NO_AUTHORITY, name
    assert revised["advance.fighter_1_to_2_fixed.maximum_18"]["c13"] == ["legal"]
    assert revised["advance.fighter_1_to_2_fixed.invented_maximum_30"]["c13"] == [
        "inconsistent hit_points.maximum (record 18)"
    ]
    assert revised["repair.maximum_changed_to_99"]["c13"] == [
        "inconsistent hit_points.maximum (record 11)"
    ]


if __name__ == "__main__":
    main()
