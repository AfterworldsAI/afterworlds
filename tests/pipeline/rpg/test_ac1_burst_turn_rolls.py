"""#231 AC1: controlled negatives for Burst of Ingenuity on the turn-start
death save, the ``initiative`` operation and first aid (CRD Issue 15d, M1).

These rolls were held before any die until their certificates joined the
Reaction-answer rules. The comparison now expects them executed
(``ac1_contributors.json``, ``burst_of_ingenuity`` cases 31 and 36-40).
These controls show that the comparison catches both ways back to the old
behavior:

* the old hold, by narrowing ``service._ANSWERABLE_ONCE_CERTIFIED``;
* the silent wrong outcome before ``lifecycle.roll`` read the take. The
  record said the Reaction was taken, but the total ignored it.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.rpg import checks, lifecycle, service
from tests.pipeline.rpg import test_prose_holds
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _indices,
    _rows,
    compare,
    observe,
)

ROW = "burst_of_ingenuity"
ROUTES = ("death_save", "initiative_check", "first_aid")


def _executed(routes: tuple[str, ...]) -> set[int]:
    return _indices(ROW, lambda c: c["expect"] == "executed" and c["route"] in routes)


def _case_of(problem: str) -> int:
    return int(problem.split("[", 1)[1].split("]", 1)[0])


def test_the_catalogue_expects_these_rolls_executed() -> None:
    """The reviewed outcomes: a take and a decline on the death save, and a
    take on each of the other two, each paired with a stated-empty silent."""
    assert _executed(ROUTES) == {31, 36, 37, 39}
    silent = _indices(ROW, lambda c: c["expect"] == "silent" and c["route"] in ROUTES)
    assert silent == {32, 38, 40}
    assert compare(ROW) == []


def test_narrowing_the_certified_operations_restores_the_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without ``service._ANSWERABLE_ONCE_CERTIFIED`` (the old hold), each of
    these takes and declines is reported refused by name. Every other case
    is unchanged, including the silent stated-empty pairs."""
    monkeypatch.setattr(service, "_ANSWERABLE_ONCE_CERTIFIED", {})
    expected = _executed(ROUTES)
    problems = compare(ROW)
    assert {_case_of(p) for p in problems} == expected, problems
    for i in expected:
        assert any(
            p.startswith(f"{ROW}[{i}] applicable")
            and "expected executed, observed refused_naming" in p
            for p in problems
        ), problems


@pytest.mark.parametrize("index", [31, 37, 39])
def test_a_restored_hold_comes_before_any_die(
    monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    """The restored hold refuses before the refused Turn draws a die (the
    removal run that attributes it rolls its own)."""
    monkeypatch.setattr(service, "_ANSWERABLE_ONCE_CERTIFIED", {})
    made: list[Any] = []
    low = test_prose_holds._low_dice

    def counting() -> Any:
        dice = low()
        made.append(dice)
        return dice

    monkeypatch.setattr(test_prose_holds, "_low_dice", counting)
    got, detail = observe(_rows()[ROW], _rows()[ROW]["cases"][index])
    assert got == "refused_naming", detail
    assert made and not made[0].roll.called


@pytest.mark.parametrize(
    ("module", "routes"),
    [(lifecycle, ("death_save",)), (checks, ("initiative_check", "first_aid"))],
    ids=["death_save", "checks"],
)
def test_a_total_that_ignores_the_take_is_reported(
    monkeypatch: pytest.MonkeyPatch, module: Any, routes: tuple[str, ...]
) -> None:
    """With the roll's ``bonus`` zeroed as *module* draws it, the record still
    states the take, but its total does not move. Each take with a declined
    baseline is reported as not showing its movement, even though its
    outcome class (executed) is unchanged. For ``lifecycle`` this is the
    defect before this batch."""
    drawn = module.request
    monkeypatch.setattr(
        module,
        "request",
        lambda *a, **k: drawn(*a, **k).model_copy(update={"bonus": 0}),
    )
    cases = _rows()[ROW]["cases"]
    expected = {
        i
        for i in _executed(ROUTES)
        if "baseline" in cases[i] and cases[i]["route"] in routes
    }
    assert expected
    problems = [p for p in compare(ROW) if _case_of(p) in _executed(ROUTES)]
    assert {_case_of(p) for p in problems} == expected, problems
    assert all('does not show \'"moved": ' in p for p in problems), problems
