"""What changes at run time for the three C12 stat blocks (#231).

For the Shadow, Vampire Spawn and Vampire, runs each consumer of a creature's
own standing roll traits on the superseded C11 successor (as it behaved while
C11 was the certified release: the certified projection is pointed at C11 for
that side only, in memory) and on the selected C12 successor, and writes what
each returns: a roll's Disadvantage sources, or the typed refusal. Consumers:

* Initiative at combat entry (``encounters._creature`` and its sunlight
  entries);
* saving throws (``saves.prepare``) and a contest's ability check
  (``contests._creature``, with the Owner-adopted S1 component applied in
  memory on both sides, as the tests do), each with the sunlight finding of
  the creature's entry absent, lit and shaded;
* an attack against the creature (``attacks.creature_traits``, defending);
* the creature's own attack entries on the executable roster.

Read-only. Run from the repository root with ``src`` first on ``PYTHONPATH``:

    PYTHONPATH=src python review-15d-m1/recording-c12/recert/behaviour_matrix.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path.insert(0, ".")
from afterworlds.ingestion.mechanical.oracle import (  # noqa: E402
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    AbilityScore,
)
from afterworlds.models.rpg import ContestParticipant, SubjectRef  # noqa: E402
from afterworlds.pipeline.rpg import (  # noqa: E402
    attacks,
    capability,
    contests,
    encounters,
    roster,
    saves,
)
from afterworlds.pipeline.rpg.capability import (  # noqa: E402
    AdjudicationRefusal,
    Operation,
    certify,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature  # noqa: E402
from tests.services.dnd5e_state.builders import (  # noqa: E402
    index_for,
    real_index,
    s1_entry,
    s1_index,
)

OUT = Path(__file__).with_name("behaviour-matrix.json")
C11 = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"
THREE = (
    "monsters.shadow.shadow",
    "monsters.vampires.vampire_spawn",
    "monsters.vampires.vampire",
)


def attempt(fn: Any) -> Any:
    try:
        return fn()
    except AdjudicationRefusal as refusal:
        return {"refused": refusal.kind.value, "detail": str(refusal)}


def side(index: Any, with_s1: Any, template: str) -> dict[str, Any]:
    creature = replace(_creature(template), index=index)
    creature = replace(creature, stored=replace(creature.stored, binding=index.binding))
    ref = SubjectRef(kind="creature", subject_id=creature.subject_id)

    def initiative() -> dict[str, Any]:
        group = encounters._creature((ref,), creature, False)  # noqa: SLF001
        return {
            "modifier": group.modifier,
            "disadvantage_in_sunlight": list(group.in_sunlight),
            "needs_a_sunlight_call": bool(group.in_sunlight),
        }

    def save(ability: AbilityScore, lit: bool | None) -> dict[str, Any]:
        prepared = saves.prepare(
            replace(creature, in_sunlight=lit), ability, 12, "evidence/dc"
        )
        return {
            "expression": prepared.expression,
            "disadvantage_sources": list(prepared.disadvantage_sources),
        }

    def contest(ability: AbilityScore, lit: bool | None) -> dict[str, Any]:
        contestant = replace(creature, index=with_s1, in_sunlight=lit)
        contestant = replace(
            contestant, stored=replace(contestant.stored, binding=with_s1.binding)
        )
        prepared = contests._creature(  # noqa: SLF001
            contestant,
            ability,
            None,
            certify(Operation.CONTEST, with_s1),
            ContestParticipant(subject=ref, ability=ability.value),
        )
        return {
            "modifier": prepared.modifier,
            "disadvantage_sources": list(prepared.disadvantage_sources),
        }

    def attacked() -> dict[str, Any]:
        out = attacks._Modifiers()  # noqa: SLF001
        attacks.creature_traits(creature, creature, True, out, attacking=False)
        return {
            "advantage": list(out.advantage),
            "disadvantage": list(out.disadvantage),
        }

    findings = (("no_finding", None), ("in_sunlight", True), ("not_in_sunlight", False))
    return {
        "initiative": attempt(initiative),
        "saving_throws": {
            ability.value: {
                finding: attempt(lambda a=ability, v=lit: save(a, v))
                for finding, lit in findings
            }
            for ability in AbilityScore
        },
        "contest_checks": {
            ability.value: {
                finding: attempt(lambda a=ability, v=lit: contest(a, v))
                for finding, lit in findings
            }
            for ability in AbilityScore
        },
        "attacked": attempt(attacked),
        "own_attack_entries_on_roster": sorted(
            e for e in roster.EXECUTABLE if e.startswith(f"{template}:")
        ),
    }


def collapse(by_ability: dict[str, Any]) -> Any:
    """One value when every ability gives the same result."""
    values = list(by_ability.values())
    return values[0] if all(v == values[0] for v in values) else by_ability


def main() -> None:
    prior = load_accepted_inputs(C11)
    new, new_s1 = real_index(), s1_index()
    old, old_s1 = index_for(prior), index_for(prior, (s1_entry(),))
    certified = capability.CERTIFIED_RELEASE
    matrix: dict[str, Any] = {}
    for template in THREE:
        after = side(new, new_s1, template)
        # C11 as it behaved while it was the certified release.
        capability.CERTIFIED_RELEASE = (
            *certified[:2],
            old.binding.mechanical_projection_uuid,
        )
        try:
            before = side(old, old_s1, template)
        finally:
            capability.CERTIFIED_RELEASE = certified
        for result in (before, after):
            result["saving_throws"] = collapse(result["saving_throws"])
            result["contest_checks"] = collapse(result["contest_checks"])
        matrix[template] = {
            "c11": before,
            "c12": after,
            "changed": sorted(k for k in after if after[k] != before[k]),
        }
    OUT.write_text(
        json.dumps(matrix, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
    for template, row in matrix.items():
        print(template, "changed:", row["changed"])
        for key in row["changed"]:
            print("  ", key)
            print("     c11:", json.dumps(row["c11"][key], sort_keys=True)[:400])
            print("     c12:", json.dumps(row["c12"][key], sort_keys=True)[:400])


if __name__ == "__main__":
    main()
