"""What changes at run time between the C21 and C22 successors (#231).

It runs only after C22 is recorded and selected.
``../../recording-c21/recert/behaviour_matrix.py`` moved on one release. C22
types the schema-34 sheet grants (``speed_grant``, ``speed_increase``,
``damage_response_grant``, ``condition_save_advantage``) and two more
accepted-family ``unarmored_armor_class`` facts, and moves 19 components to
``mixed``; it sets no ``applies_when``. The counts are read from the reviewed
candidate (``../../candidate-c22/c22.json``), not fixed here. It compares
recorded C21 (loaded by path) with the selected C22:

* the facts added on the touched records (and ``SIBLING_RECORDS``, which
  must not change) equal the reviewed candidate's, by component; none is
  removed;
* the components whose ``applies_when`` changed are exactly the candidate's
  ``component_applicability`` (none), with its values; the components whose
  handling changed are exactly its ``handling_moves``;
* the new-family facts in the release go from 0 to the candidate's count;
* the delivered readers: each module under ``src/`` outside
  ``ingestion/mechanical`` naming a new fact type, or the record key of a
  fact of an accepted family (Monk Unarmored Defense, Draconic Resilience),
  with the names it uses, equal ``READERS``; a reader added or dropped since
  this head refuses until reviewed;
* the executable operations whose governing procedure reads a changed
  component;
* the in-memory variant the sheet cases used before recording holds exactly
  the recorded facts, applicability and handling on its components. The
  variant is never imported here: ``freeze_variant_input.py`` wrote it,
  while it existed and C21 was still selected, to
  ``diagnostic-variant-input.json``, and the variant is rebuilt from recorded
  C21 by path, so the check reproduces on a fresh checkout after the
  fixture is retired.

Read-only apart from its evidence file, written before the checks. Run from
the repository root:

    python -c "import sys; sys.path[:0] = ['src', '.']; import runpy; \
runpy.run_path('review-15d-m1/recording-c22/recert/behaviour_matrix.py', \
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
CANDIDATE = REPO / "review-15d-m1/candidate-c22/c22.json"
VARIANT_INPUT = HERE / "diagnostic-variant-input.json"
FOLLOWUP = HERE.parent / "recorded-followup.json"
C21_NAME = "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
C21_PROJECTION = "cb7617d4-474c-57bb-8582-445d6d544202"
SRC = REPO / "src/afterworlds"
#: Delivered readers on the recording head (2026-12-14 UTC, working tree over
#: ``fb95b3ea`` with peers' uncommitted edits: ``defense.py`` (modified,
#: ``70565e5e…``) and ``trait_legality.py`` (untracked, ``25d1ff9f…``) are
#: peer working copies; ``advancement.py`` ``a1a85412…`` and
#: ``srd_inventory.py`` ``4a6484ec…`` are committed). A change refuses until
#: reviewed.
READERS = {
    "pipeline/rpg/advancement.py": [
        "classes.monk.unarmored_defense",
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
    ],
    "pipeline/rpg/defense.py": [
        "classes.monk.unarmored_defense",
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
    ],
    "pipeline/rpg/srd_inventory.py": ["classes.monk.unarmored_defense"],
    "pipeline/rpg/trait_legality.py": [
        "DamageResponseGrantFact",
        "SpeedGrantFact",
        "SpeedIncreaseFact",
    ],
}
#: Records beside the touched ones whose facts must not change: the native
#: builder's ``SIBLINGS`` outside the touched records (Rage and its held
#: Resistance, the Barbarian's Unarmored Defense, Monster Death).
SIBLING_RECORDS = [
    "classes.barbarian.rage",
    "classes.barbarian.unarmored_defense",
    "play.damage_and_healing",
]


def canon(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True)


def compact(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """An applicability payload without its unset fields: the candidate
    states only the set ones, the projection emits every field."""
    if payload is None:
        return None
    return {k: v for k, v in payload.items() if v not in (None, False, [], {})}


def candidate_by_component(candidate: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in candidate["facts"]:
        out.setdefault(f"{f['record_key']}/{f['component_key']}", []).append(
            canon(f["fact"])
        )
    return {k: sorted(v) for k, v in sorted(out.items())}


def candidate_component_changes(
    candidate: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """The candidate's applicability and handling changes, keyed as here."""
    applicability = {
        f"{x['record_key']}/{x['component_key']}": canon(x["applies_when"])
        for x in candidate["component_applicability"]
    }
    handling = {
        f"{x['record_key']}/{x['component_key']}": [x["from"], x["to"]]
        for x in candidate["handling_moves"]
    }
    return dict(sorted(applicability.items())), dict(sorted(handling.items()))


def diff(
    before: dict[str, list[str]], after: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Per component, the canonical facts in *after* and not in *before*."""
    return {
        k: sorted(set(v) - set(before.get(k, [])))
        for k, v in sorted(after.items())
        if set(v) - set(before.get(k, []))
    }


def changed(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    """Per component, ``[before, after]`` where they differ."""
    return {
        k: [before.get(k), v] for k, v in sorted(after.items()) if before.get(k) != v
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


def rebuild_variant(
    c21: dict[str, dict[str, Any]], frozen: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Recorded C21's view of each frozen component, with the frozen added
    facts applied as the runtime variant did, and its applicability and
    handling where the variant set them (an index variant does; a facts-only
    injection does not, so only its facts are compared). *c21* maps
    component key to ``{"facts", "applies_when", "handling"}``; the frozen
    values are already canonical."""
    out = {}
    for x in frozen["components"]:
        key = f"{x['record_key']}/{x['component_key']}"
        out[key] = {
            "facts": sorted([*c21[key]["facts"], *x["added_facts"]]),
            **{f: x[f] for f in ("applies_when", "handling") if f in x},
        }
    return out


def variant_equals(
    variant: dict[str, dict[str, Any]], recorded: dict[str, dict[str, Any]]
) -> bool:
    """Every field the variant set equals the recording's, on every
    component it touched."""
    return bool(variant) and all(
        recorded.get(k, {}).get(f) == v
        for k, x in variant.items()
        for f, v in x.items()
    )


def problems(evidence: dict[str, Any], followup: dict[str, Any]) -> list[str]:
    out = []
    if evidence["bindings"] != {"c21": C21_PROJECTION, "c22": followup["projection"]}:
        out.append(f"bindings {evidence['bindings']}")
    if not evidence["added_equal_the_reviewed_candidate"]:
        out.append("added facts differ from the reviewed candidate")
    if evidence["removed"]:
        out.append(f"facts removed {evidence['removed']}")
    if not evidence["applicability_equal_the_reviewed_candidate"]:
        out.append(f"applicability changed {evidence['applicability_changed']}")
    if not evidence["handling_equal_the_reviewed_candidate"]:
        out.append(f"handling changed {evidence['handling_changed']}")
    want = evidence["candidate_new_family_facts"]
    if evidence["new_family_facts_in_the_release"] != {"c21": 0, "c22": want}:
        out.append(f"new-family facts {evidence['new_family_facts_in_the_release']}")
    if evidence["readers"] != READERS:
        out.append(f"readers changed since preparation: {evidence['readers']}")
    if not evidence["diagnostic_variant_equals_recorded"]:
        out.append("the diagnostic runtime variant differs from the recording")
    return out


def main() -> None:
    sys.path.insert(0, ".")
    from afterworlds.ingestion.mechanical import representation
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        load_accepted_inputs,
    )
    from afterworlds.ingestion.mechanical.projection import applicability_payload
    from afterworlds.ingestion.mechanical.representation import fact_payload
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
    touched = sorted({f["record_key"] for f in candidate["facts"]})
    # Facts of an accepted family are found by their record key instead.
    reused = sorted(
        {
            f["record_key"]
            for f in candidate["facts"]
            if f["fact"]["family"] not in families
        }
    )
    records = sorted(set(touched) | set(SIBLING_RECORDS))
    sides = {
        "c21": index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C21_NAME)),
        "c22": real_index(),
    }

    def view(index: Any) -> dict[str, dict[str, Any]]:
        return {
            f"{key}/{comp.semantic_key}": {
                "facts": sorted(canon(fact_payload(f.fact)) for f in comp.facts),
                "applies_when": canon(
                    compact(applicability_payload(comp.applies_when))
                ),
                "handling": comp.handling.value,
            }
            for key in records
            for comp in index.records[key].components
        }

    views = {k: view(i) for k, i in sides.items()}

    def part(side: str, field: str) -> dict[str, Any]:
        return {k: v[field] for k, v in views[side].items()}

    added = diff(part("c21", "facts"), part("c22", "facts"))
    applicability = changed(part("c21", "applies_when"), part("c22", "applies_when"))
    handling = changed(part("c21", "handling"), part("c22", "handling"))
    want_applicability, want_handling = candidate_component_changes(candidate)
    components_changed = set(added) | set(applicability) | set(handling)
    variant = rebuild_variant(views["c21"], json.loads(VARIANT_INPUT.read_bytes()))
    evidence: dict[str, Any] = {
        "bindings": {
            k: str(i.binding.mechanical_projection_uuid) for k, i in sides.items()
        },
        "records": records,
        "facts_on_the_records": {
            k: sum(len(c["facts"]) for c in v.values()) for k, v in views.items()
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
        "removed": diff(part("c22", "facts"), part("c21", "facts")),
        "applicability_changed": applicability,
        "applicability_equal_the_reviewed_candidate": {
            k: v[1] for k, v in applicability.items()
        }
        == want_applicability
        and all(v[0] == canon(None) for v in applicability.values()),
        "handling_changed": handling,
        "handling_equal_the_reviewed_candidate": handling == want_handling,
        "readers": readers(SRC, [*types, *reused]),
        "operations_reading_a_changed_component": sorted(
            op.value
            for op, cap in MANIFEST.items()
            if cap.status is CapabilityStatus.EXECUTABLE
            and any(
                f"{r}/{c}" in components_changed
                for r, c in _governing(sides["c22"], op)
            )
        ),
        "diagnostic_variant_components": sorted(variant),
        "diagnostic_variant_equals_recorded": variant_equals(variant, views["c22"]),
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
