"""What changes at run time between the C15 and C16 successors (#231).

C16 adds only the 336 ``creature_experience_points`` facts, one per creature
profile, and no delivered code reads them. This compares the superseded C15
successor (loaded natively) with the selected C16 successor:

* the new facts: none on C15; on C16 exactly the reviewed candidate's 336;
* every other fact on every component of the 336 creature records (what the
  creature attack, save, move, Initiative and sunlight readers pick by type)
  is identical;
* no module under ``src/`` outside ``ingestion/mechanical`` names the new fact
  type, so no runtime or mapper reader exists.

Read-only. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c16/recert/behaviour_matrix.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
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
    CreatureExperiencePointsFact,
    fact_payload,
)
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

HERE = Path(__file__).resolve()
OUT = HERE.with_name("behaviour-matrix.json")
CANDIDATE = HERE.parents[2] / "candidate-c16/c16.json"
C15_FILE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
C15_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
C16_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
NEW = CreatureExperiencePointsFact


def facts(index: Any, records: list[str], new: bool) -> dict[str, list[str]]:
    """Each component's facts of the new type (``new``) or of every other
    type, as canonical payloads."""
    out = {}
    for key in records:
        for comp in index.records[key].components:
            out[f"{key}/{comp.semantic_key}"] = sorted(
                json.dumps(fact_payload(f.fact), sort_keys=True)
                for f in comp.facts
                if isinstance(f.fact, NEW) == new
            )
    return out


def readers_of_new_type() -> list[str]:
    src = HERE.parents[3] / "src/afterworlds"
    return sorted(
        p.relative_to(src).as_posix()
        for p in src.rglob("*.py")
        if not p.is_relative_to(src / "ingestion/mechanical")
        and NEW.__name__ in p.read_text("utf-8")
    )


def main() -> None:
    sides = {"c15": index_for(load_accepted_inputs(C15_FILE)), "c16": real_index()}
    creatures = sorted(
        k for k, r in sides["c16"].records.items() if r.kind.value == "creature"
    )
    new_facts = {
        k: {c: v for c, v in facts(i, creatures, True).items() if v}
        for k, i in sides.items()
    }
    candidate = {
        f"{f['record_key']}/{f['component_key']}": [
            json.dumps(f["fact"], sort_keys=True)
        ]
        for f in json.loads(CANDIDATE.read_bytes())["facts"]
    }
    others = {k: facts(i, creatures, False) for k, i in sides.items()}
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "creature_records": len(creatures),
        "new_family_facts": {k: len(v) for k, v in new_facts.items()},
        "new_family_facts_equal_the_reviewed_candidate": new_facts["c16"] == candidate,
        "every_other_fact_on_the_creature_records_identical": others["c15"]
        == others["c16"],
        "components_compared": len(others["c16"]),
        "src_modules_outside_ingestion_naming_the_new_fact_type": (
            readers_of_new_type()
        ),
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(json.dumps(evidence, indent=1, sort_keys=True))

    assert evidence["bindings"] == {"c15": C15_PROJECTION, "c16": C16_PROJECTION}
    assert len(creatures) == 336
    assert evidence["new_family_facts"] == {"c15": 0, "c16": 336}
    assert evidence["new_family_facts_equal_the_reviewed_candidate"]
    assert evidence["every_other_fact_on_the_creature_records_identical"]
    assert evidence["src_modules_outside_ingestion_naming_the_new_fact_type"] == []


if __name__ == "__main__":
    main()
