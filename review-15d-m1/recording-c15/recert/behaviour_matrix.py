"""What changes at run time between the C14 and C15 successors (#231).

C15 adds only the 12 ``class_primary_ability`` facts and the one
``multiclass_prerequisite`` fact, and no delivered code reads them. This runs
the delivered readers that touch the same records on the superseded C14
successor (loaded natively) and on the selected C15 successor and shows they
answer the same:

* the new facts: none on C14, exactly the 13 approved on C15;
* every other fact on the 13 touched records and the twelve
  ``as_a_multiclass_character`` grant records (what ``grants`` and
  ``sheet_legality`` pick by type from them) is identical;
* ``sheet_legality.hit_point_rules`` (equal rules) and the 27 sheet and
  revision cases of ``../../recording-c14/recert/`` through
  ``hit_point_failures`` and ``revision_failures``;
* no module under ``src/`` outside ``ingestion/mechanical`` names either new
  fact type, so no runtime or mapper reader exists.

Read-only. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c15/recert/behaviour_matrix.py', \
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
    ClassPrimaryAbilityFact,
    MulticlassPrerequisiteFact,
    fact_payload,
)
from afterworlds.pipeline.rpg.sheet_legality import (  # noqa: E402
    hit_point_failures,
    hit_point_rules,
    revision_failures,
)
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

HERE = Path(__file__).resolve()
OUT = HERE.with_name("behaviour-matrix.json")
PACKET = HERE.parents[2] / "native-c15/reports/c15-preview.json"
C14_FILE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
C14_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
C15_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
NEW = (ClassPrimaryAbilityFact, MulticlassPrerequisiteFact)
CLASSES = [
    f"classes.{c}"
    for c in [
        "barbarian",
        "bard",
        "cleric",
        "druid",
        "fighter",
        "monk",
        "paladin",
        "ranger",
        "rogue",
        "sorcerer",
        "warlock",
        "wizard",
    ]
]
RECORDS = [
    *CLASSES,
    *(f"{k}.as_a_multiclass_character" for k in CLASSES),
    "character_creation.multiclassing",
]

# The C14 matrix's 27 cases, reused unchanged (that file is not edited).
_spec = importlib.util.spec_from_file_location(
    "c14_matrix", HERE.parents[2] / "recording-c14/recert/behaviour_matrix.py"
)
assert _spec and _spec.loader
c14 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c14)


def facts(index: Any, new: bool) -> dict[str, list[str]]:
    """Each touched component's facts of the new types (``new``) or of every
    other type, as canonical payloads."""
    out = {}
    for key in RECORDS:
        record = index.records.get(key)
        assert record is not None, key
        for comp in record.components:
            out[f"{key}/{comp.semantic_key}"] = sorted(
                json.dumps(fact_payload(f.fact), sort_keys=True)
                for f in comp.facts
                if isinstance(f.fact, NEW) == new
            )
    return out


def readers_of_new_types() -> list[str]:
    src = HERE.parents[3] / "src/afterworlds"
    names = [t.__name__ for t in NEW]
    return sorted(
        p.relative_to(src).as_posix()
        for p in src.rglob("*.py")
        if not p.is_relative_to(src / "ingestion/mechanical")
        and any(n in p.read_text("utf-8") for n in names)
    )


def main() -> None:
    sides = {"c14": index_for(load_accepted_inputs(C14_FILE)), "c15": real_index()}
    sheets, revisions, level_1 = c14.cases()
    out = c14.c13.outcome
    packet = json.loads(PACKET.read_bytes())
    new_facts = {
        k: {c: v for c, v in facts(i, True).items() if v} for k, i in sides.items()
    }
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "new_family_facts": new_facts,
        "new_family_facts_equal_the_approved_packet": new_facts["c15"]
        == {
            k: [json.dumps(v, sort_keys=True)]
            for k, v in (
                (
                    f"{key}/core_traits",
                    {"family": "class_primary_ability", **stated},
                )
                for key, stated in packet["native"]["entry_cases"]["stated"].items()
            )
        }
        | {
            "character_creation.multiclassing/prerequisites": [
                json.dumps(packet["native"]["entry_cases"]["rule"], sort_keys=True)
            ]
        },
        "every_other_fact_on_the_touched_records_identical": facts(sides["c14"], False)
        == facts(sides["c15"], False),
        "components_compared": len(facts(sides["c15"], False)),
        "hit_point_rules_equal": hit_point_rules(sides["c14"])
        == hit_point_rules(sides["c15"]),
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
        "src_modules_outside_ingestion_naming_the_new_fact_types": (
            readers_of_new_types()
        ),
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    for section in ("sheet", "revision_of_fighter_1_maximum_11"):
        for name, row in evidence[section].items():
            print(f"{name}: C14 {row['c14']} | C15 {row['c15']}")

    assert evidence["bindings"] == {"c14": C14_PROJECTION, "c15": C15_PROJECTION}
    assert new_facts["c14"] == {} and len(new_facts["c15"]) == 13
    assert evidence["new_family_facts_equal_the_approved_packet"]
    assert evidence["every_other_fact_on_the_touched_records_identical"]
    assert evidence["hit_point_rules_equal"]
    for section in ("sheet", "revision_of_fighter_1_maximum_11"):
        for name, row in evidence[section].items():
            assert row["c14"] == row["c15"], (name, row)
    assert (
        len(evidence["sheet"]) + len(evidence["revision_of_fighter_1_maximum_11"]) == 27
    )
    assert evidence["src_modules_outside_ingestion_naming_the_new_fact_types"] == []


if __name__ == "__main__":
    main()
