"""#231 M2: ``rest._uses_of`` reads each feature record once.

C27 grants Action Surge at Fighter 2 and 17 (one entitlement, two progression
entries). Its one ``feature_uses`` fact is one rule, not two; two distinct
facts counting the same counter still refuse before anything is regained."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from afterworlds.pipeline.rpg import rest
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

OWNER = "classes.fighter"
FEATURE = "classes.fighter.action_surge"


@dataclass(frozen=True)
class _Ref:
    record_key: str


@dataclass(frozen=True)
class _Uses:
    count_from: _Ref
    entitlement_key: str
    tag: str = "a"


@dataclass(frozen=True)
class _Entry:
    entitlement_key: str
    level: int


class _Index:
    def progression(self, key: str) -> list[_Entry]:
        assert key == OWNER
        return [
            _Entry(FEATURE, 2),
            _Entry("classes.fighter.other", 3),
            _Entry(FEATURE, 17),
        ]


@dataclass(frozen=True)
class _Counter:
    source: _Ref
    entitlement_key: str


def _run(monkeypatch: pytest.MonkeyPatch, facts: dict[str, list[Any]]) -> Any:
    monkeypatch.setattr(rest, "FeatureUsesFact", _Uses)
    monkeypatch.setattr(rest, "facts_of", lambda index, key: facts.get(key, []))
    counter = _Counter(_Ref(OWNER), FEATURE)
    return rest._uses_of(_Index(), counter)  # type: ignore[arg-type]  # noqa: SLF001


def test_a_feature_granted_at_two_levels_counts_its_one_fact_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fact = _Uses(_Ref(OWNER), FEATURE)
    assert _run(monkeypatch, {FEATURE: [fact]}) == (fact, FEATURE)


@pytest.mark.parametrize(
    "facts",
    [
        # Two distinct facts on the one feature record.
        {FEATURE: [_Uses(_Ref(OWNER), FEATURE), _Uses(_Ref(OWNER), FEATURE, "b")]},
        # The same counter typed by another feature record too.
        {
            FEATURE: [_Uses(_Ref(OWNER), FEATURE)],
            "classes.fighter.other": [_Uses(_Ref(OWNER), FEATURE)],
        },
    ],
    ids=["two_facts_one_record", "two_records"],
)
def test_genuinely_conflicting_typed_uses_still_refuse(
    monkeypatch: pytest.MonkeyPatch, facts: dict[str, list[Any]]
) -> None:
    with pytest.raises(AdjudicationRefusal, match="two typed uses count"):
        _run(monkeypatch, facts)
