"""The Hit Point rules of the recorded C13 successor, for sheet-legality tests.

``sheet_legality.hit_point_rules`` reads them from the selected binding
(``real_index``, now the recorded C18, which carries C13's Hit Point facts
unchanged). The ``c13`` fixture returns exactly that,
after checking it against raw candidate C13 (``candidate_rules``), so the
tests run on the binding's own facts and nothing is stood in.

``c12_index`` is the superseded C12 successor, loaded natively: the binding
that states no Hit Point rule.

Every candidate value is read from the candidate file at the digest its
validator passed (``validation.json``); none is written here.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from functools import cache, lru_cache
from pathlib import Path

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    AcceptedInputs,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.pipeline.rpg.sheet_legality import HitPointIncrease, HitPointRules
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.services.dnd5e_state.builders import index_for, real_index

C13 = Path(__file__).parents[3] / "review-15d-m1/candidate-c13/c13.json"
C12_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c12.json"
C12_PROJECTION = "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6"


@cache
def c12_inputs() -> AcceptedInputs:
    """The superseded C12 successor, loaded from its committed file."""
    return load_accepted_inputs(COMMITTED_ORACLE_DIR / C12_FILE)


@cache
def c12_index() -> AuthorityIndex:
    """C12 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(c12_inputs())
    assert str(index.binding.mechanical_projection_uuid) == C12_PROJECTION
    return index


@lru_cache(maxsize=1)
def candidate_rules() -> HitPointRules:
    data = C13.read_bytes()
    # The digest the candidate's own validator passed, not a copy kept here.
    validated = json.loads(C13.with_name("validation.json").read_bytes())["c13_sha256"]
    assert hashlib.sha256(data).hexdigest() == validated, "C13 is not the validated one"
    rows = json.loads(data)["facts"]

    def of(family: str) -> list[dict[str, object]]:
        return [r for r in rows if r["fact"]["family"] == family]

    def by_class(when: str) -> dict[str, int]:
        return {
            r["fact"]["class_key"]: r["fact"]["base"]
            for r in of("class_hit_points")
            if r["fact"]["when"] == when
        }

    (gain,) = of("level_hit_point_gain")
    (multiclass,) = of("multiclass_hit_points")
    increases = of("hit_point_maximum_increase")
    # The one increase that is not held through a source: it is what lets the
    # check apply the current Constitution modifier to every level attained.
    (per_modifier,) = (
        r["fact"]
        for r in increases
        if r["fact"]["per"] == "level_attained_per_modifier_point"
    )
    assert (per_modifier["amount"], per_modifier["modifier"]) == (1, "constitution")
    assert gain["fact"]["or_fixed_value"] is True
    return HitPointRules(
        dice={r["record_key"]: DieSize(r["fact"]["die"]) for r in of("hit_point_die")},
        level_1=by_class("level_1"),
        fixed=by_class("level_gained_fixed"),
        minimum_gain=gain["fact"]["minimum_total"],
        level_1_at_character_level=multiclass["fact"][
            "level_1_hit_points_at_character_level"
        ],
        increases=tuple(
            HitPointIncrease(
                record_key=r["record_key"],
                component_key=r["component_key"],
                amount=r["fact"]["amount"],
                per=r["fact"]["per"],
                class_key=r["fact"]["class_key"],
            )
            for r in increases
            if r["fact"] is not per_modifier
        ),
    )


def _stated(rules: HitPointRules) -> list[tuple[object, ...]]:
    """An increase as the candidate states it. The level its source is gained
    at is not in the candidate's fact: the binding reads it from the source
    component's own ``progression_entry``."""
    return sorted(
        dataclasses.astuple(dataclasses.replace(i, gained_at_class_level=None))
        for i in rules.increases
    )


@pytest.fixture()
def c13() -> HitPointRules:
    """What the selected binding states, which is what the candidate typed."""
    rules = sheet_legality.hit_point_rules(real_index())
    assert rules is not None, "the selected binding states no Hit Point rule"
    theirs = candidate_rules()
    assert dataclasses.replace(rules, increases=()) == dataclasses.replace(
        theirs, increases=()
    )
    assert _stated(rules) == _stated(theirs)
    return rules
