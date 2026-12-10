"""What changes at run time between the C16 and C17 successors (#231).

C17 adds nine facts on four components of two Barbarian records
(``classes.barbarian.rage`` and ``classes.barbarian.primal_knowledge``): six
in schema-29 families and three in long-accepted ones (``action_economy``,
and two ``advantage``). This compares the superseded C16 successor (loaded
natively) with the selected C17 successor:

* the candidate's facts: on C17 exactly the reviewed candidate's nine, on
  the four components; on C16 none of the six new families;
* every other fact on every component of the two records is identical;
* no module under ``src/`` outside ``ingestion/mechanical`` names a new
  fact type, so no runtime or mapper reader of them exists on this head;
* the reused families: the delivered readers of ``AdvantageFact`` and
  ``ActionEconomyFact`` read them from condition records, creature stat
  blocks and fixed glossary components only, never from a class feature.
  The admission mechanism that keeps a Barbarian's rolls as on C16 is
  ``checks.CHECK_CONTRIBUTING_FEATURES``: a character holding Rage or
  Primal Knowledge has its ability checks refused, on both successors. Saves
  name no Rage contributor (``saves.SAVE_CONTRIBUTORS``): no state records
  an active Rage on this head, so a save never reads it.

Read-only. Run from the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c17/recert/behaviour_matrix.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, ".")
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    CheckAbilityOptionFact,
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectLastsFact,
    EffectMaximumDurationFact,
    FeatureUsesFact,
    fact_payload,
)
from afterworlds.pipeline.rpg.checks import (  # noqa: E402
    CHECK_CONTRIBUTING_FEATURES,
)
from afterworlds.pipeline.rpg.saves import SAVE_CONTRIBUTORS  # noqa: E402
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

HERE = Path(__file__).resolve()
OUT = HERE.with_name("behaviour-matrix.json")
CANDIDATE = HERE.parents[2] / "candidate-c17/c17.json"
C16_FILE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
C16_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
C17_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
RECORDS = ["classes.barbarian.primal_knowledge", "classes.barbarian.rage"]
NEW = (
    EffectLastsFact,
    CheckAbilityOptionFact,
    FeatureUsesFact,
    EffectEndsEarlyFact,
    EffectExtensionFact,
    EffectMaximumDurationFact,
)
REUSED = ("AdvantageFact", "ActionEconomyFact")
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
    sides = {"c16": index_for(load_accepted_inputs(C16_FILE)), "c17": real_index()}
    facts = {k: by_component(i) for k, i in sides.items()}
    candidate: dict[str, list[str]] = {}
    for f in json.loads(CANDIDATE.read_bytes())["facts"]:
        candidate.setdefault(f"{f['record_key']}/{f['component_key']}", []).append(
            json.dumps(f["fact"], sort_keys=True)
        )
    candidate = {k: sorted(v) for k, v in candidate.items()}
    added = {
        k: sorted(set(v) - set(facts["c16"].get(k, [])))
        for k, v in facts["c17"].items()
        if set(v) - set(facts["c16"].get(k, []))
    }
    removed = {
        k: sorted(set(v) - set(facts["c17"].get(k, [])))
        for k, v in facts["c16"].items()
        if set(v) - set(facts["c17"].get(k, []))
    }
    new_family = {
        k: sum(
            isinstance(f.fact, NEW)
            for key in RECORDS
            for comp in i.records[key].components
            for f in comp.facts
        )
        for k, i in sides.items()
    }
    modules = _modules()
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "records": RECORDS,
        "facts_on_the_records": {
            k: sum(map(len, v.values())) for k, v in facts.items()
        },
        "new_family_facts": new_family,
        "added_equal_the_reviewed_candidate": added == candidate,
        "added": added,
        "removed": removed,
        "components_compared": len(facts["c17"]),
        "src_modules_outside_ingestion_naming_a_new_fact_type": sorted(
            m for m, text in modules.items() if any(t.__name__ in text for t in NEW)
        ),
        "src_modules_outside_ingestion_reading_a_reused_family": {
            m: sorted(
                set(re.findall(r"classes\.barbarian\.(?:rage|primal_knowledge)", text))
            )
            for m, text in sorted(modules.items())
            if any(re.search(rf"\b{t}\b", text) for t in REUSED)
        },
        "checks_hold_rage_and_primal_knowledge": set(RECORDS)
        <= CHECK_CONTRIBUTING_FEATURES,
        "saves_name_no_rage_contributor": not set(RECORDS) & set(SAVE_CONTRIBUTORS),
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(json.dumps(evidence, indent=1, sort_keys=True))

    assert evidence["bindings"] == {"c16": C16_PROJECTION, "c17": C17_PROJECTION}
    assert new_family == {"c16": 0, "c17": 6}
    assert evidence["added_equal_the_reviewed_candidate"], added
    assert removed == {}, removed
    assert sum(map(len, added.values())) == 9 and len(added) == 4
    assert evidence["facts_on_the_records"] == {"c16": 1, "c17": 10}
    assert evidence["src_modules_outside_ingestion_naming_a_new_fact_type"] == []
    # The reused families' readers name neither record, except the checks
    # hold list, which refuses them.
    readers = evidence["src_modules_outside_ingestion_reading_a_reused_family"]
    assert {m: v for m, v in readers.items() if v} == {
        "pipeline/rpg/checks.py": [
            "classes.barbarian.primal_knowledge",
            "classes.barbarian.rage",
        ]
    }, readers
    assert evidence["checks_hold_rage_and_primal_knowledge"]
    assert evidence["saves_name_no_rage_contributor"]


if __name__ == "__main__":
    main()
