"""What changes at run time between the C17 and C18 successors (#231).

C18 adds one fact, in the schema-30 family ``effect_entry_restriction``:
Rage's entry refused while wearing Heavy armor, on
``classes.barbarian.rage/rage``. This compares the superseded C17 successor
(loaded natively) with the selected C18 successor:

* the candidate's fact: on C18 exactly the reviewed candidate's one, on its
  component; on C17 none of the new family;
* every other fact on every component of the two Barbarian records C17
  typed is identical, C17's donning early end on ``rage/duration`` included;
* no module under ``src/`` outside ``ingestion/mechanical`` names the new
  fact type, so no runtime or mapper reader of it exists on this head (the
  Rules Package override path reaches it only through the shared
  ``validation.feature_effect_placement_violations`` placement check);
* the admission mechanism that keeps a Barbarian's rolls as on C17 is
  unchanged: ``checks.CHECK_CONTRIBUTING_FEATURES`` refuses the checks of a
  character holding Rage, and saves name no Rage contributor
  (``saves.SAVE_CONTRIBUTORS``).

Read-only. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c18/recert/behaviour_matrix.py', \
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
    EffectEntryRestrictionFact,
    fact_payload,
)
from afterworlds.pipeline.rpg.checks import (  # noqa: E402
    CHECK_CONTRIBUTING_FEATURES,
)
from afterworlds.pipeline.rpg.saves import SAVE_CONTRIBUTORS  # noqa: E402
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

HERE = Path(__file__).resolve()
OUT = HERE.with_name("behaviour-matrix.json")
CANDIDATE = HERE.parents[2] / "candidate-c18/c18.json"
C17_FILE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
C17_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
C18_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"
RECORDS = ["classes.barbarian.primal_knowledge", "classes.barbarian.rage"]
NEW = (EffectEntryRestrictionFact,)
SRC = HERE.parents[3] / "src/afterworlds"


def _canon(fact: Any) -> str:
    return json.dumps(fact_payload(fact), sort_keys=True)


def by_component(index: Any) -> dict[str, list[str]]:
    """Every fact on every component of the two records, canonical."""
    return {
        f"{key}/{comp.semantic_key}": sorted(_canon(f.fact) for f in comp.facts)
        for key in RECORDS
        for comp in index.records[key].components
    }


def _modules() -> dict[str, str]:
    return {
        p.relative_to(SRC).as_posix(): p.read_text("utf-8")
        for p in SRC.rglob("*.py")
        if not p.is_relative_to(SRC / "ingestion/mechanical")
    }


def main() -> None:
    sides = {"c17": index_for(load_accepted_inputs(C17_FILE)), "c18": real_index()}
    facts = {k: by_component(i) for k, i in sides.items()}
    candidate: dict[str, list[str]] = {}
    for f in json.loads(CANDIDATE.read_bytes())["facts"]:
        candidate.setdefault(f"{f['record_key']}/{f['component_key']}", []).append(
            json.dumps(f["fact"], sort_keys=True)
        )
    candidate = {k: sorted(v) for k, v in candidate.items()}
    added = {
        k: sorted(set(v) - set(facts["c17"].get(k, [])))
        for k, v in facts["c18"].items()
        if set(v) - set(facts["c17"].get(k, []))
    }
    removed = {
        k: sorted(set(v) - set(facts["c18"].get(k, [])))
        for k, v in facts["c17"].items()
        if set(v) - set(facts["c18"].get(k, []))
    }
    new_family = {
        k: sum(
            isinstance(f.fact, NEW)
            for r in i.records.values()
            for comp in r.components
            for f in comp.facts
        )
        for k, i in sides.items()
    }
    modules = _modules()
    duration = "classes.barbarian.rage/duration"
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "records": RECORDS,
        "facts_on_the_records": {
            k: sum(map(len, v.values())) for k, v in facts.items()
        },
        "new_family_facts_in_the_release": new_family,
        "added_equal_the_reviewed_candidate": added == candidate,
        "added": added,
        "removed": removed,
        "components_compared": len(facts["c18"]),
        "donning_early_end_on_the_duration": {
            k: any(_donning(x) for x in v[duration]) for k, v in facts.items()
        },
        "duration_facts_identical": facts["c17"][duration] == facts["c18"][duration],
        "src_modules_outside_ingestion_naming_the_new_fact_type": sorted(
            m for m, text in modules.items() if any(t.__name__ in text for t in NEW)
        ),
        "checks_hold_rage": "classes.barbarian.rage" in CHECK_CONTRIBUTING_FEATURES,
        "saves_name_no_rage_contributor": not set(RECORDS) & set(SAVE_CONTRIBUTORS),
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(json.dumps(evidence, indent=1, sort_keys=True))

    assert evidence["bindings"] == {"c17": C17_PROJECTION, "c18": C18_PROJECTION}
    assert new_family == {"c17": 0, "c18": 1}
    assert evidence["added_equal_the_reviewed_candidate"], added
    assert added == {
        "classes.barbarian.rage/rage": [
            json.dumps(
                {
                    "family": "effect_entry_restriction",
                    "refused_while_wearing": "heavy",
                },
                sort_keys=True,
            )
        ]
    }, added
    assert removed == {}, removed
    assert evidence["facts_on_the_records"] == {"c17": 10, "c18": 11}
    assert evidence["donning_early_end_on_the_duration"] == {"c17": True, "c18": True}
    assert evidence["duration_facts_identical"]
    assert evidence["src_modules_outside_ingestion_naming_the_new_fact_type"] == []
    assert evidence["checks_hold_rage"]
    assert evidence["saves_name_no_rage_contributor"]


def _donning(canonical: str) -> bool:
    """An ``effect_ends_early`` fact naming Heavy armor donned."""
    fact = json.loads(canonical)
    return fact.get("family") == "effect_ends_early" and any(
        w.get("dons_armor") == "heavy" for w in fact.get("when", [])
    )


if __name__ == "__main__":
    main()
