"""What changes at run time between the C18 and C19 successors (#231).

PREPARED BEFORE APPROVAL; it runs only after C19 is recorded and selected.
C19 adds seventeen facts on fourteen components (Rage's three benefits, the
rest rules, Trance, Resourceful, Only One at a Time and Barbarian Unarmored
Defense; ``../../candidate-c19/c19.json``). Unlike C18, delivered readers of
the new families already exist, so this is not a "no roll changes" matrix.
It compares recorded C18 (loaded by path) with the selected C19:

* the facts added on the touched records (and the Barbarian record, whose
  class table Rage Damage also cites) equal the reviewed candidate's, by
  component; none is removed;
* the new-family facts in the release go from 0 to the candidate's count;
* the delivered readers: each module under ``src/`` outside
  ``ingestion/mechanical`` naming a new fact type, with the types it names,
  equal ``READERS`` (a reader added or dropped since preparation refuses
  until reviewed);
* the executable operations whose governing procedure reads a changed
  component: these read typed authority on C19 where C18 had prose only;
* the in-memory ``c19_variant`` the diagnostic Rage runs used
  (``tests/pipeline/rpg/test_rage_combat.py``) holds exactly the recorded
  facts on its components, so those runs exercised what was recorded.

Read-only apart from its evidence file, written before the checks. Run from
the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c19/recert/behaviour_matrix.py', \
run_name='__main__')"
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "behaviour-matrix.json"
CANDIDATE = REPO / "review-15d-m1/candidate-c19/c19.json"
FOLLOWUP = HERE.parent / "recorded-followup.json"
C18_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
C18_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"
SRC = REPO / "src/afterworlds"
#: The delivered readers of the schema-31 families on the recording head:
#: those at preparation (2026-12-11), plus the sheet's base Armor Class
#: choice (``5258a21a``, #231), committed after preparation.
READERS = {
    "services/dnd5e_state/validation.py": ["UnarmoredArmorClassFact"],
    "pipeline/rpg/defense.py": ["UnarmoredArmorClassFact"],
    "pipeline/rpg/rage.py": ["AttackDamageBonusFact", "EffectProhibitionFact"],
    "pipeline/rpg/rest.py": [
        "HeroicInspirationGainFact",
        "HeroicInspirationLimitFact",
        "RestActivityFact",
        "RestAlternativeFact",
        "RestInterruptionFact",
        "RestMinimumDurationFact",
        "RestResumptionFact",
        "RestStartRequirementFact",
    ],
}


def canon(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True)


def candidate_by_component(candidate: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in candidate["facts"]:
        out.setdefault(f"{f['record_key']}/{f['component_key']}", []).append(
            canon(f["fact"])
        )
    return {k: sorted(v) for k, v in sorted(out.items())}


def diff(
    before: dict[str, list[str]], after: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Per component, the canonical facts in *after* and not in *before*."""
    return {
        k: sorted(set(v) - set(before.get(k, [])))
        for k, v in sorted(after.items())
        if set(v) - set(before.get(k, []))
    }


def readers(src: Path, names: list[str]) -> dict[str, list[str]]:
    """Modules outside ``ingestion/mechanical`` naming any of *names*."""
    out = {}
    for p in sorted(src.rglob("*.py")):
        if p.is_relative_to(src / "ingestion/mechanical"):
            continue
        text = p.read_text("utf-8")
        hit = sorted(n for n in names if n in text)
        if hit:
            out[p.relative_to(src).as_posix()] = hit
    return out


def problems(evidence: dict[str, Any], followup: dict[str, Any]) -> list[str]:
    out = []
    if evidence["bindings"] != {"c18": C18_PROJECTION, "c19": followup["projection"]}:
        out.append(f"bindings {evidence['bindings']}")
    if not evidence["added_equal_the_reviewed_candidate"]:
        out.append("added facts differ from the reviewed candidate")
    if evidence["removed"]:
        out.append(f"facts removed {evidence['removed']}")
    want = evidence["candidate_new_family_facts"]
    if evidence["new_family_facts_in_the_release"] != {"c18": 0, "c19": want}:
        out.append(f"new-family facts {evidence['new_family_facts_in_the_release']}")
    if evidence["readers"] != READERS:
        out.append(f"readers changed since preparation: {evidence['readers']}")
    if not evidence["diagnostic_variant_equals_recorded"]:
        out.append("the diagnostic c19_variant differs from the recorded facts")
    return out


def main() -> None:
    sys.path.insert(0, ".")
    from afterworlds.ingestion.mechanical import representation
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        load_accepted_inputs,
    )
    from afterworlds.ingestion.mechanical.representation import fact_payload
    from afterworlds.pipeline.rpg.capability import (
        MANIFEST,
        CapabilityStatus,
        _governing,
    )
    from tests.pipeline.rpg import test_rage_combat as diagnostic
    from tests.services.dnd5e_state.builders import index_for, real_index

    candidate = json.loads(CANDIDATE.read_bytes())
    families = set(candidate["schema_delta"]["new_families"])
    types = sorted(
        n
        for n, t in vars(representation).items()
        if isinstance(t, type)
        and n.endswith("Fact")
        and getattr(getattr(t, "FAMILY", None), "value", None) in families
    )
    assert len(types) == len(families), types
    records = sorted({f["record_key"] for f in candidate["facts"]}) + [
        "classes.barbarian"
    ]
    sides = {
        "c18": index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C18_NAME)),
        "c19": real_index(),
    }

    def by_component(index: Any) -> dict[str, list[str]]:
        return {
            f"{key}/{comp.semantic_key}": sorted(
                canon(fact_payload(f.fact)) for f in comp.facts
            )
            for key in records
            for comp in index.records[key].components
        }

    facts = {k: by_component(i) for k, i in sides.items()}
    added = diff(facts["c18"], facts["c19"])
    changed = set(added)
    variant = by_component(diagnostic.c19_variant.__wrapped__())
    variant_keys = sorted(
        k for k in variant if variant[k] != facts["c18"].get(k) and k in facts["c19"]
    )
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "records": records,
        "facts_on_the_records": {
            k: sum(map(len, v.values())) for k, v in facts.items()
        },
        "candidate_new_family_facts": sum(
            f["fact"]["family"] in families for f in candidate["facts"]
        ),
        "new_family_facts_in_the_release": {
            k: sum(
                fact_payload(f.fact)["family"] in families
                for r in i.records.values()
                for comp in r.components
                for f in comp.facts
            )
            for k, i in sides.items()
        },
        "added": added,
        "added_equal_the_reviewed_candidate": added
        == candidate_by_component(candidate),
        "removed": diff(facts["c19"], facts["c18"]),
        "readers": readers(SRC, types),
        "operations_reading_a_changed_component": sorted(
            op.value
            for op, cap in MANIFEST.items()
            if cap.status is CapabilityStatus.EXECUTABLE
            and any(f"{r}/{c}" in changed for r, c in _governing(sides["c19"], op))
        ),
        "diagnostic_variant_components": variant_keys,
        "diagnostic_variant_equals_recorded": bool(variant_keys)
        and all(variant[k] == facts["c19"][k] for k in variant_keys),
    }
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    print(json.dumps(evidence, indent=1, sort_keys=True))
    found = problems(evidence, json.loads(FOLLOWUP.read_bytes()))
    if found:
        raise SystemExit("BEHAVIOUR MATRIX REFUSED: " + "; ".join(found))
    print("behaviour matrix passed")


if __name__ == "__main__":
    main()
