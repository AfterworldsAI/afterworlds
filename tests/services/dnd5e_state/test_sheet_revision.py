"""CRD Issue 15d, AC2 -- Hit Point legality through the owning paths, on a
real database: setup's candidate validation, and the advancement and repair
owner (``rpg_sheet``). Failed writes, reload, and current Hit Points kept
apart from the maximum.

The binding's content is the selected release's, the recorded C19 successor
(``srd_content``, holding C13's Hit Point facts unchanged), whose own Hit
Point facts the paths read; ``c13`` checks them against the raw candidate.
``NO_RULE`` drops the record that states the gain rule, to model a binding
that states no Hit Point rule, as C12 and earlier do
(``tests/pipeline/rpg/test_sheet_legality.py`` proves that on C12 itself).
No inventory row closes here.
"""

# ruff: noqa: F811 - the c13 fixture is imported, then requested by name
from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest
from pydantic import ValidationError

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg.sheet_legality import HitPointRules
from afterworlds.services import rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state import service
from afterworlds.services.dnd5e_state.authority import current_binding
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StaleRevisionError,
)
from tests.pipeline.rpg.c13_rules import c13  # noqa: F401 - fixture
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
)
from tests.services.dnd5e_state.conftest import NOW, Table, new_character, new_story

Seeder = Callable[..., None]
FIGHTER = "classes.fighter"
LEVEL_1 = HitPointGain(method="level_1")
FIXED = HitPointGain(method="fixed")


def fighter(
    gains: tuple[HitPointGain, ...] | None,
    maximum: int,
    *,
    current: int | None = None,
    level: int | None = None,
) -> Dnd5eCharacterState:
    """A complete Fighter (Constitution 13, so +1) with this evidence and
    the proficiencies and training its sources state."""
    level = level or len(gains or ())
    # A Fighter gains its subclass at level 3 (classes.md).
    champion = "classes.fighter.champion" if level >= 3 else None
    base = legal_character(
        real_index(), FIGHTER, level, hit_die=DieSize.D10, subclass=champion
    )
    hit_points = HitPoints(
        current=maximum if current is None else current, maximum=maximum, temporary=0
    )
    return base.model_copy(update={"hit_point_gains": gains, "hit_points": hit_points})


#: Without the record that states the gain rule, a binding states no Hit
#: Point rule the check can apply.
NO_RULE = ("character_creation.level_advancement",)


def seeded(table: Table, srd_content: Seeder, without: tuple[str, ...] = ()) -> None:
    """Give the package's current binding the committed SRD's records. The
    binding is resolved in a committing transaction, so its override-set
    version is retained for the sessions that replay it."""
    with table.factory() as s, s.begin():
        binding = current_binding(s, table.package, now=NOW)
    srd_content(binding, without=without)


def stored(
    table: Table,
    srd_content: Seeder,
    state: Dnd5eCharacterState,
    without: tuple[str, ...] = (),
) -> UUID:
    """*state* as an existing sheet. The CRD Issue 2b service validates
    identities, not legality, so it stores an illegal maximum as it always
    has: that is the sheet to repair."""
    seeded(table, srd_content, without)
    with table.factory() as s, s.begin():
        sheet = new_character(s, new_story(s))
        service.create_character(s, sheet, table.package, state, now=NOW)
    return sheet


def reloaded(table: Table, sheet: UUID) -> tuple[int, Dnd5eCharacterState]:
    with table.factory() as s:
        found = service.read_character(s, sheet)
    return found.revision, found.state


def refused(
    table: Table, sheet: UUID, state: Dnd5eCharacterState, revision: int = 1
) -> InvalidStateError:
    with pytest.raises(InvalidStateError) as caught, table.factory() as s, s.begin():
        rpg_sheet.revise_character(s, sheet, state, expected_revision=revision, now=NOW)
    return caught.value


def revise(
    table: Table, sheet: UUID, state: Dnd5eCharacterState, revision: int = 1
) -> None:
    with table.factory() as s, s.begin():
        rpg_sheet.revise_character(s, sheet, state, expected_revision=revision, now=NOW)


def problems(table: Table, sheet: UUID) -> list[tuple[FailureCode, str]]:
    with table.factory() as s:
        found = rpg_sheet.hit_point_problems(s, sheet, now=NOW)
    return [(f.code, f.path) for f in found]


def test_an_advancement_commits_and_survives_reload(
    table: Table, srd_content: Seeder, c13: HitPointRules
) -> None:
    wounded = fighter((LEVEL_1,), 11, current=4)
    sheet = stored(table, srd_content, wounded)
    rolled = HitPointGain(method="rolled", roll=7)
    advanced = fighter((LEVEL_1, rolled), 19, current=4)
    revise(table, sheet, advanced)
    revision, state = reloaded(table, sheet)
    assert (revision, state) == (2, advanced)
    assert state.hit_points is not None
    # The maximum moved; the current Hit Points are their own value.
    assert (state.hit_points.maximum, state.hit_points.current) == (19, 4)
    assert state.hit_point_gains == (LEVEL_1, rolled)
    assert problems(table, sheet) == []
    # The fixed increase is the permitted alternative at the next level.
    revise(table, sheet, fighter((LEVEL_1, rolled, FIXED), 26, current=4), 2)
    assert reloaded(table, sheet)[0] == 3


def test_a_refused_or_stale_revision_leaves_the_last_valid_state(
    table: Table, srd_content: Seeder, c13: HitPointRules
) -> None:
    valid = fighter((LEVEL_1,), 11)
    sheet = stored(table, srd_content, valid)
    invented = fighter((LEVEL_1, FIXED), 30)
    (failure,) = refused(table, sheet, invented).failures
    assert (failure.code, failure.path) == (
        FailureCode.INCONSISTENT,
        "hit_points.maximum",
    )
    assert failure.detail.endswith("record 18")
    assert reloaded(table, sheet) == (1, valid)
    # A legal revision computed against a superseded revision cannot commit.
    with pytest.raises(StaleRevisionError), table.factory() as s, s.begin():
        rpg_sheet.revise_character(
            s, sheet, fighter((LEVEL_1, FIXED), 18), expected_revision=7, now=NOW
        )
    assert reloaded(table, sheet) == (1, valid)
    # The mismatch names its repair, and the corrected revision is accepted.
    revise(table, sheet, fighter((LEVEL_1, FIXED), 18))
    assert reloaded(table, sheet) == (2, fighter((LEVEL_1, FIXED), 18))


def test_an_existing_sheet_is_repaired_through_the_same_path(
    table: Table, srd_content: Seeder, c13: HitPointRules
) -> None:
    # Stored before this evidence was kept, with a maximum its build does not
    # state (a level 2 Fighter with 7).
    old = fighter(None, 7, level=2)
    sheet = stored(table, srd_content, old)
    assert problems(table, sheet) == [(FailureCode.MISSING_STATE, "hit_point_gains")]
    # Ordinary changes that do not touch the maximum still commit.
    inspired = old.model_copy(update={"heroic_inspiration": True})
    revise(table, sheet, inspired)
    # An advancement does not: the evidence is asked for first.
    (asked,) = refused(table, sheet, fighter(None, 14, level=3), 2).failures
    assert (asked.code, asked.path) == (FailureCode.MISSING_STATE, "hit_point_gains")
    assert f"level 2 {FIGHTER}: the d10 result rolled, or fixed" in asked.detail
    # Supplying it shows the mismatch and the value to record...
    evidence = inspired.model_copy(update={"hit_point_gains": (LEVEL_1, FIXED)})
    (mismatch,) = refused(table, sheet, evidence, 2).failures
    assert mismatch.detail.endswith("record 18")
    assert reloaded(table, sheet) == (2, inspired)
    # ...and the corrected sheet is revalidated, stored and reloads legal.
    repaired = evidence.model_copy(
        update={"hit_points": HitPoints(current=7, maximum=18, temporary=0)}
    )
    revise(table, sheet, repaired, 2)
    assert reloaded(table, sheet) == (3, repaired)
    assert problems(table, sheet) == []


def test_under_a_binding_with_no_rule_an_advancement_is_refused_unwritten(
    table: Table, srd_content: Seeder
) -> None:
    """What C12 and earlier bindings do: nothing is judged, nothing changed."""
    valid = fighter((LEVEL_1,), 11)
    sheet = stored(table, srd_content, valid, NO_RULE)
    assert problems(table, sheet) == [
        (FailureCode.MISSING_AUTHORITY, "hit_points.maximum")
    ]
    (failure,) = refused(table, sheet, fighter((LEVEL_1, FIXED), 18)).failures
    assert failure.code is FailureCode.MISSING_AUTHORITY
    assert reloaded(table, sheet) == (1, valid)
    revise(table, sheet, valid.model_copy(update={"heroic_inspiration": True}))
    assert reloaded(table, sheet)[0] == 2


def test_a_sheet_stored_before_the_evidence_was_kept_still_loads() -> None:
    document = fighter((LEVEL_1,), 11).model_dump(mode="json")
    del document["hit_point_gains"]
    assert Dnd5eCharacterState.model_validate(document).hit_point_gains is None
    two_for_one_level = [{"method": "level_1"}, {"method": "fixed"}]
    for malformed in (
        {**document, "hit_point_gains": two_for_one_level},
        {**document, "hit_point_gains": [{"method": "fixed", "roll": 3}]},
        {**document, "hit_point_gains": [{"method": "rolled"}]},
    ):
        with pytest.raises(ValidationError):
            Dnd5eCharacterState.model_validate(malformed)


def candidate_problems(table: Table, state: Dnd5eCharacterState) -> list[str]:
    with table.factory() as s:
        _, found = rpg_setup.validate_candidate(
            s, table.package, state.model_dump(mode="json"), [], now=NOW
        )
    return found


def test_setup_shows_an_illegal_maximum_and_accepts_the_correction(
    table: Table, srd_content: Seeder, c13: HitPointRules
) -> None:
    seeded(table, srd_content)
    assert candidate_problems(table, fighter((LEVEL_1,), 11)) == []
    (invented,) = candidate_problems(table, fighter((LEVEL_1,), 12))
    assert invented.startswith("inconsistent at hit_points.maximum")
    assert invented.endswith("record 11")
    (unevidenced,) = candidate_problems(table, fighter(None, 11, level=1))
    assert unevidenced.startswith("missing_state at hit_point_gains")


def test_setup_under_a_binding_with_no_rule_does_not_judge_the_maximum(
    table: Table, srd_content: Seeder
) -> None:
    """Under a binding that states no Hit Point rule (C12 and earlier)
    creation is unvalidated, so a rules-inconsistent maximum is admitted.
    Evidence is final once stored, so none is taken that cannot be judged."""
    seeded(table, srd_content, NO_RULE)
    assert candidate_problems(table, fighter(None, 99, level=1)) == []
    (unjudged,) = candidate_problems(table, fighter((LEVEL_1,), 11))
    assert unjudged.startswith("hit_point_gains: this Rules Package states no")
