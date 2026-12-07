"""Hit Point rules read from raw candidate C13, for sheet-legality tests.

C13 is **not accepted authority**: no binding states these rules, and
``sheet_legality.hit_point_rules`` answers ``None`` for every accepted one.
The ``c13`` fixture stands the candidate's values in for that one reader, so
the check can be exercised before a successor is recorded. Evidence gathered
this way proves the check, not a playable rule: it closes no inventory row.

Every value is read from the candidate file at its pinned digest; none is
written here.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.pipeline.rpg.sheet_legality import HitPointIncrease, HitPointRules

C13 = Path(__file__).parents[3] / "review-15d-m1/candidate-c13/c13.json"
C13_SHA256 = "d0b0bb4c92f4a20b3b2af350c2b729b75dd95cdefec666cdde5fda2479710221"  # noqa: E501  # pragma: allowlist secret


@lru_cache(maxsize=1)
def candidate_rules() -> HitPointRules:
    data = C13.read_bytes()
    assert hashlib.sha256(data).hexdigest() == C13_SHA256, "C13 is not the pinned one"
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


@pytest.fixture()
def c13(monkeypatch: pytest.MonkeyPatch) -> HitPointRules:
    rules = candidate_rules()
    monkeypatch.setattr(sheet_legality, "hit_point_rules", lambda index: rules)
    return rules
