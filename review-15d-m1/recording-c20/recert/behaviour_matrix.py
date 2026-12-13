"""What changes at run time between the C19 and C20 successors (#231).

PREPARED BEFORE APPROVAL; it runs only after C20 is recorded and selected.
``../../recording-c19/recert/behaviour_matrix.py`` moved on one release.
C20 types Relentless Rage, Persistent Rage, the Hit Point ceiling and (in the
revision under way at preparation) Feral Instinct; the counts are read from
the reviewed candidate (``../../candidate-c20/c20.json``), not fixed here.
Delivered readers of the new families exist, so this is not a "no roll
changes" matrix. It compares recorded C19 (loaded by path) with the
selected C20:

* the facts added on the touched records (and the Barbarian and Rage
  records, which the replacements name and must not change) equal the
  reviewed candidate's, by component; none is removed;
* the new-family facts in the release go from 0 to the candidate's count;
* the delivered readers: each module under ``src/`` outside
  ``ingestion/mechanical`` naming a new fact type, with the types it names,
  equal ``READERS`` (a reader added or dropped since preparation refuses
  until reviewed: the runtime was still being written at preparation);
* the executable operations whose governing procedure reads a changed
  component: these read typed authority on C20 where C19 had prose only;
* the in-memory ``c20_fixture`` the runtime cases used before recording
  (recorded C19 with the candidate's payloads added) holds exactly the
  recorded facts on its components, so those runs exercised what was
  recorded. The fixture was retired once C20 was selected (``6af2a32e``);
  its payloads (``C20_FACTS`` there) are kept verbatim in
  ``diagnostic-variant-input.json`` and the variant is rebuilt here from
  recorded C19 by path, so the check reproduces on a fresh checkout. The
  first run (on the live fixture, 2026-12-13) wrote the same evidence.

Read-only apart from its evidence file, written before the checks. Run from
the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c20/recert/behaviour_matrix.py', \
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
CANDIDATE = REPO / "review-15d-m1/candidate-c20/c20.json"
VARIANT_INPUT = HERE / "diagnostic-variant-input.json"
FOLLOWUP = HERE.parent / "recorded-followup.json"
C19_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
C19_PROJECTION = "4b8a3123-4f46-55f8-9692-fa6e31a940ae"
SRC = REPO / "src/afterworlds"
#: The delivered readers of the schema-32 families at preparation
#: (2026-12-12, working tree over ``1b98790e`` with the runtime peers'
#: uncommitted edits). The runtime was still being written, so expect to
#: review and update this on the recording head; a change refuses until then.
READERS = {
    "pipeline/rpg/rage.py": [
        "EffectDurationReplacementFact",
        "EffectEndsEarlyReplacementFact",
        "FeatureUseRestorationFact",
        "HitPointCeilingFact",
        "ZeroHitPointSaveOptionFact",
    ],
}
#: Records beside the touched ones whose facts must not change: the class
#: table and Rage, which Persistent Rage's replacements name.
SIBLING_RECORDS = ["classes.barbarian", "classes.barbarian.rage"]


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
    if evidence["bindings"] != {"c19": C19_PROJECTION, "c20": followup["projection"]}:
        out.append(f"bindings {evidence['bindings']}")
    if not evidence["added_equal_the_reviewed_candidate"]:
        out.append("added facts differ from the reviewed candidate")
    if evidence["removed"]:
        out.append(f"facts removed {evidence['removed']}")
    want = evidence["candidate_new_family_facts"]
    if evidence["new_family_facts_in_the_release"] != {"c19": 0, "c20": want}:
        out.append(f"new-family facts {evidence['new_family_facts_in_the_release']}")
    if evidence["readers"] != READERS:
        out.append(f"readers changed since preparation: {evidence['readers']}")
    if not evidence["diagnostic_variant_equals_recorded"]:
        out.append("the diagnostic c20_fixture differs from the recorded facts")
    return out


def main() -> None:
    sys.path.insert(0, ".")
    from afterworlds.ingestion.mechanical import representation
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        load_accepted_inputs,
    )
    from afterworlds.ingestion.mechanical.representation import (
        fact_from_payload,
        fact_payload,
    )
    from afterworlds.pipeline.rpg.capability import (
        MANIFEST,
        CapabilityStatus,
        _governing,
    )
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
    records = sorted(
        {f["record_key"] for f in candidate["facts"]} | set(SIBLING_RECORDS)
    )
    sides = {
        "c19": index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C19_NAME)),
        "c20": real_index(),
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
    added = diff(facts["c19"], facts["c20"])
    changed = set(added)
    # The retired fixture: each component's C19 facts, then its payloads,
    # decoded and re-encoded as the fixture's index held them.
    variant = dict(facts["c19"])
    for f in json.loads(VARIANT_INPUT.read_bytes())["facts"]:
        key = f"{f['record_key']}/{f['component_key']}"
        variant[key] = sorted(
            [
                *facts["c19"][key],
                *(canon(fact_payload(fact_from_payload(p))) for p in f["payloads"]),
            ]
        )
    variant_keys = sorted(
        k for k in variant if variant[k] != facts["c19"].get(k) and k in facts["c20"]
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
        "removed": diff(facts["c20"], facts["c19"]),
        "readers": readers(SRC, types),
        "operations_reading_a_changed_component": sorted(
            op.value
            for op, cap in MANIFEST.items()
            if cap.status is CapabilityStatus.EXECUTABLE
            and any(f"{r}/{c}" in changed for r, c in _governing(sides["c20"], op))
        ),
        "diagnostic_variant_components": variant_keys,
        "diagnostic_variant_equals_recorded": bool(variant_keys)
        and all(variant[k] == facts["c20"][k] for k in variant_keys),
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
