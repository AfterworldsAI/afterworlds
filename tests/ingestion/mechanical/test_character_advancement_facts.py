"""Schema 26 family (CRD Issue 15d, raw candidate C14): the printed rows of
the Character Advancement table.

Covers the payload boundary, the intrinsic invariants, schema legality and
the relational rule, on the candidate's own 20 payloads (read from its file
at its pinned digest; none is retyped here) and on wrong versions of them.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ComponentDraft,
    MalformedFactPayloadError,
    RecordDraft,
    RecordKind,
    RepresentationDraft,
    fact_from_payload,
    fact_invariant_violations,
    fact_payload,
    post_schema_3_violations,
)
from afterworlds.ingestion.mechanical.schema_lift import (
    SCHEMA_25_VERSION,
    SCHEMA_26_VERSION,
)
from afterworlds.ingestion.mechanical.validation import validate_representation
from tests.ingestion.mechanical.conftest import bound_corpus, build_ledger

C14 = Path(__file__).parents[3] / "review-15d-m1/candidate-c14/c14.json"
C14_SHA256 = "225ba4b0821a2e522a9c4fe13d5a5d5be7bdaaafa48c72c6c1966575ec17749d"  # noqa: E501  # pragma: allowlist secret
_DATA = C14.read_bytes()
assert hashlib.sha256(_DATA).hexdigest() == C14_SHA256, "C14 is not the pinned one"
ROWS: list[dict[str, Any]] = json.loads(_DATA)["facts"]
LEVEL_5 = dict(next(r["fact"] for r in ROWS if r["fact"]["level"] == 5))
RECORD = "character_creation.level_advancement"


def test_the_candidate_states_levels_1_to_20_in_one_family_on_one_component() -> None:
    assert {r["fact"]["family"] for r in ROWS} == {"character_advancement_row"}
    assert [r["fact"]["level"] for r in ROWS] == list(range(1, 21))
    assert {(r["record_key"], r["component_key"]) for r in ROWS} == {
        (RECORD, "character_advancement")
    }
    thresholds = [r["fact"]["experience_points"] for r in ROWS]
    assert thresholds[0] == 0 and thresholds == sorted(set(thresholds))


@pytest.mark.parametrize("row", ROWS, ids=[str(r["fact"]["level"]) for r in ROWS])
def test_every_candidate_payload_round_trips_and_is_schema_26_only(
    row: dict[str, Any],
) -> None:
    fact = fact_from_payload(row["fact"])
    assert fact_invariant_violations(fact) == ()
    assert fact_payload(fact) == row["fact"]
    assert post_schema_3_violations(fact, SCHEMA_26_VERSION) == []
    assert post_schema_3_violations(fact, SCHEMA_25_VERSION)


@pytest.mark.parametrize(
    "change",
    [{"level": 0}, {"experience_points": -1}, {"proficiency_bonus": 0}],
    ids=["level", "experience_points", "proficiency_bonus"],
)
def test_a_number_below_its_printed_domain_is_refused(change: dict[str, int]) -> None:
    findings = fact_invariant_violations(fact_from_payload({**LEVEL_5, **change}))
    assert any("below" in f for f in findings), findings


@pytest.mark.parametrize(
    "payload",
    [
        {**LEVEL_5, "experience_points": "6,500"},
        {**LEVEL_5, "level": None},
        {**LEVEL_5, "awarded_by": "player"},
        {k: v for k, v in LEVEL_5.items() if k != "proficiency_bonus"},
    ],
)
def test_a_malformed_payload_does_not_build(payload: dict[str, Any]) -> None:
    with pytest.raises((MalformedFactPayloadError, ValueError, KeyError)):
        fact_from_payload(payload)


def _findings(*placed: tuple[str, dict[str, Any]]) -> list[str]:
    """Relational findings for rows placed on components of one record."""
    held: dict[str, list[Any]] = {}
    for component, payload in placed:
        held.setdefault(component, []).append(fact_from_payload(payload))
    draft = RepresentationDraft(
        records=(
            RecordDraft(semantic_key=RECORD, kind=RecordKind.CHARACTER_ADVANCEMENT),
        ),
        components=tuple(
            ComponentDraft(
                record_key=RECORD,
                semantic_key=component,
                handling=ComponentHandling.STRUCTURED,
                facts=tuple(facts),
            )
            for component, facts in held.items()
        ),
        prose_bindings=(),
        relationships=(),
        references=(),
        provenance=(),
    )
    found = validate_representation(draft, build_ledger(), bound_corpus())
    return [f for f in found if "character_advancement_row" in f]


def test_a_release_states_each_level_at_most_once() -> None:
    table = [("character_advancement", r["fact"]) for r in ROWS]
    assert _findings(*table) == []
    (finding,) = _findings(
        *table, ("elsewhere", {**LEVEL_5, "experience_points": 7000})
    )
    assert "level 5 is stated 2 times" in finding and "at most once" in finding


def test_a_refused_row_is_never_read_relationally() -> None:
    bad = {**LEVEL_5, "experience_points": -1}
    assert fact_invariant_violations(fact_from_payload(bad))
    assert _findings(("a", LEVEL_5), ("b", bad)) == []
