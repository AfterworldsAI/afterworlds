"""C28 (schema 40) candidate facts for tests only — CRD Issue 15d (#231) M2.

Schema 40 has landed and the selected release records every candidate fact
(``review-15d-m2/native-c28/candidate/c28.json``) at its component. A
positive test reads those real grants: :func:`require_recorded` returns the
index unchanged and fails if any candidate fact is not recorded there, never
falling back to a fabricated one. :func:`with_pending` and
:func:`without_families` stay for purpose-built negatives (a duplicated,
malformed, removed or changed fact) on an explicit in-memory variant.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.rules_authority.application import EffectiveFact

CANDIDATE = (
    Path(__file__).parents[3]
    / "review-15d-m2"
    / "native-c28"
    / "candidate"
    / "c28.json"
)


@lru_cache(maxsize=1)
def _entries() -> tuple[dict[str, Any], ...]:
    loaded = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    return tuple(loaded["facts"] if isinstance(loaded, dict) else loaded)


def landed(*where: tuple[str, str]) -> dict[tuple[str, str], list[object]]:
    """The candidate's facts at each of *where*, as their landed schema 40
    classes (``fact_from_payload``)."""
    return {
        w: [
            fact_from_payload(e["fact"])
            for e in _entries()
            if (e["record_key"], e["component_key"]) == w
        ]
        for w in where
    }


def require_recorded(index: AuthorityIndex, *where: tuple[str, str]) -> AuthorityIndex:
    """*index* itself, nothing added: every candidate fact at each of *where*
    must be recorded there, equal to the candidate (:func:`recorded`). A
    positive test of the published rules reads only real grants."""
    found = landed(*where)
    empty = [w for w, facts in found.items() if not facts]
    assert not empty, f"the candidate types nothing at {empty}"
    return recorded(index, found)


def with_pending(
    index: AuthorityIndex, facts: dict[tuple[str, str], list[object]]
) -> AuthorityIndex:
    """In-memory variant for a purpose-built negative: *index* with *facts*
    added to their components (each must exist under the binding)."""
    records = dict(index.records)
    for (record_key, component), added in facts.items():
        record = records[record_key]
        assert any(c.semantic_key == component for c in record.components), component
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        facts=(
                            *c.facts,
                            *(
                                EffectiveFact(
                                    fact_key=f"c28-pending:{record_key}/{component}/{i}",
                                    fact=f,  # type: ignore[arg-type]
                                    span_ids=("c28-pending",),
                                )
                                for i, f in enumerate(added)
                            ),
                        ),
                    )
                    if c.semantic_key == component
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def recorded(
    index: AuthorityIndex, facts: dict[tuple[str, str], list[object]]
) -> AuthorityIndex:
    """*index* itself, nothing added: the selected release (C28) records
    each candidate fact (built with ``fact_from_payload``, the schema-40
    class) at the candidate's component, equal to it (checked here)."""
    for (record, component), found in facts.items():
        held = index.component(record, component)
        have = [f.fact for f in held.facts] if held is not None else []
        missing = [f for f in found if f not in have]
        assert not missing, (record, component, missing)
    return index


def without_families(index: AuthorityIndex, *families: str) -> AuthorityIndex:
    """*index* with no fact of *families*: a binding that types none of them
    (as C27 did), now that the selected release records them."""
    return dataclasses.replace(
        index,
        records={
            key: dataclasses.replace(
                record,
                components=tuple(
                    dataclasses.replace(
                        c,
                        facts=tuple(
                            f
                            for f in c.facts
                            if str(getattr(type(f.fact), "FAMILY", "")) not in families
                        ),
                    )
                    for c in record.components
                ),
            )
            for key, record in index.records.items()
        },
    )


#: The recovery lane's candidate facts, by component.
RECOVERY = (
    ("glossary.short_rest", "benefits", ("hit_point_dice_spend",)),
    ("glossary.long_rest", "benefits", ("rest_benefit",)),
    ("play.damage_and_healing", "duration", ("rest_benefit",)),
    (
        "classes.fighter.second_wind",
        "second_wind",
        ("action_economy", "feature_uses", "healing"),
    ),
    (
        "classes.paladin.lay_on_hands",
        "lay_on_hands",
        ("action_economy", "healing_pool"),
    ),
    (
        "equipment.adventuring_gear.potion_of_healing",
        "potion_of_healing",
        ("action_economy", "healing"),
    ),
    (
        "equipment.adventuring_gear.healers_kit",
        "healers_kit",
        ("item_uses", "item_stabilization"),
    ),
    # The candidate's typed regains of the class uses a rest restores
    # (C27's ``feature_uses`` family, recorded; these components untyped).
    ("classes.fighter.action_surge", "action_surge", ("feature_uses",)),
    ("classes.monk.monks_focus", "monks_focus", ("feature_uses",)),
    ("classes.paladin.channel_divinity", "channel_divinity", ("feature_uses",)),
)


def recovery_index(index: AuthorityIndex) -> AuthorityIndex:
    """*index* itself, which must record every recovery-lane candidate fact."""
    return require_recorded(index, *((r, c) for r, c, _ in RECOVERY))
