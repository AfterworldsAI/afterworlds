"""CRD Issue 15d, AC2 -- the player's sheet review and repair
(``rpg_sheet.review`` / ``rpg_sheet.repair`` and their API seam), on a real
database with the recorded C13 successor's records behind the binding.

What is proved: a repair takes Hit Point evidence only and computes the
maximum itself; nothing else on the sheet can change; a preview, a refusal, a
stale or repeated request write nothing; and no level can be gained. The
sheet that needs repair arrives the way production allows: created under a
binding that states no Hit Point rule, then adopted (CRD Issue 2b) onto one
that does. No inventory row closes here.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgHitPointEvidenceDTO, RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.api.story_bootstrap import ensure_mode_session_state
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain
from afterworlds.models.enums import StoryMode
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import adoption, service
from afterworlds.services.dnd5e_state.adoption import AdoptionStatus
from afterworlds.services.dnd5e_state.authority import current_binding
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    BindingRefusedError,
    FailureCode,
    InvalidStateError,
    StaleRevisionError,
)
from afterworlds.services.dnd5e_state.shared_changes import ChangeStatus
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
    new_story,
)
from tests.services.dnd5e_state.test_hold_and_adoption import (
    HOUSE_RULE,
    _activate,
    _request,
)
from tests.services.dnd5e_state.test_sheet_revision import (
    FIGHTER,
    FIXED,
    LEVEL_1,
    NO_RULE,
    fighter,
    seeded,
)

Seeder = Callable[..., None]
ROLLED_7 = HitPointGain(method="rolled", roll=7)
HIT_POINT_FIELDS = {"hit_point_gains", "hit_points"}


def in_story(
    table: Table,
    srd_content: Seeder,
    state: Dnd5eCharacterState,
    without: tuple[str, ...] = (),
) -> tuple[UUID, UUID]:
    """*state* as the character of an RPG story, stored as CRD Issue 2b
    stores it (identities, not legality)."""
    seeded(table, srd_content, without)
    with table.factory() as s, s.begin():
        story = new_story(s)
        ensure_mode_session_state(s, story, StoryMode.RPG, character_name="Ilse")
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        service.create_character(
            s, rpg.character_sheet_id, table.package, state, now=NOW
        )
    return story, rpg.character_sheet_id


def reloaded(table: Table, sheet: UUID) -> tuple[int, Dnd5eCharacterState]:
    with table.factory() as s:
        found = service.read_character(s, sheet)
    return found.revision, found.state


def review(table: Table, story: UUID) -> rpg_sheet.SheetReview:
    with table.factory() as s:
        return rpg_sheet.review(s, story, now=NOW)


def repair(
    table: Table,
    story: UUID,
    evidence: tuple[HitPointGain, ...] | None,
    *,
    revision: int = 1,
    confirm: bool = True,
) -> rpg_sheet.RepairProposal:
    with table.factory() as s, s.begin():
        return rpg_sheet.repair(
            s, story, evidence, expected_revision=revision, confirm=confirm, now=NOW
        )


def refused(
    table: Table,
    story: UUID,
    evidence: tuple[HitPointGain, ...] | None,
    revision: int = 1,
) -> list[tuple[FailureCode, str]]:
    with pytest.raises(InvalidStateError) as caught:
        repair(table, story, evidence, revision=revision)
    return [(f.code, f.path) for f in caught.value.failures]


def test_missing_evidence_is_supplied_and_only_hit_points_change(
    table: Table, srd_content: Seeder
) -> None:
    old = fighter(None, 7, level=2)
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert [(f.code, f.path) for f in found.problems] == [
        (FailureCode.MISSING_STATE, "hit_point_gains")
    ]
    assert [
        (a.level, a.class_record_key, a.die, a.fixed_allowed) for a in found.asks
    ] == [
        (1, FIGHTER, None, True),
        (2, FIGHTER, "d10", True),
    ]
    assert found.proposal is None  # the maximum depends on the evidence
    # A preview shows the change and writes nothing.
    evidence = (LEVEL_1, ROLLED_7)
    preview = repair(table, story, evidence, confirm=False)
    assert vars(preview) == {
        "maximum_from": 7,
        "maximum_to": 19,  # level 1: 10 + 1; level 2: 7 + 1
        "current_from": 7,
        "current_to": 7,
        "maximum_reduction": 0,
    }
    assert reloaded(table, sheet) == (1, old)
    # Confirming the same request does exactly that.
    assert repair(table, story, evidence) == preview
    revision, state = reloaded(table, sheet)
    assert revision == 2
    assert state.hit_point_gains == evidence
    assert state.hit_points is not None and old.hit_points is not None
    assert state.hit_points == old.hit_points.model_copy(update={"maximum": 19})
    # Nothing else on the sheet moved: no feat, spell, proficiency or resource.
    assert state.model_dump(exclude=HIT_POINT_FIELDS) == old.model_dump(
        exclude=HIT_POINT_FIELDS
    )
    after = review(table, story)
    assert (after.problems, after.asks, after.proposal) == ((), (), None)
    # A repeat of the delivered request is stale, and writes nothing.
    with pytest.raises(StaleRevisionError):
        repair(table, story, evidence)
    # Recorded evidence is final: better rolls are not taken afterwards.
    better = (LEVEL_1, HitPointGain(method="rolled", roll=10))
    assert refused(table, story, better, 2) == [
        (FailureCode.INCONSISTENT, "hit_point_gains")
    ]
    assert refused(table, story, None, 2) == [
        (FailureCode.INCONSISTENT, "hit_points.maximum")
    ]
    assert reloaded(table, sheet) == (2, state)


def test_a_maximum_the_build_does_not_state_is_corrected(
    table: Table, srd_content: Seeder
) -> None:
    invented = fighter((LEVEL_1, FIXED), 30, current=25)
    story, sheet = in_story(table, srd_content, invented)
    found = review(table, story)
    assert [(f.code, f.path) for f in found.problems] == [
        (FailureCode.INCONSISTENT, "hit_points.maximum")
    ]
    assert found.asks == ()
    # Current Hit Points cannot exceed the corrected maximum.
    assert found.proposal is not None
    assert vars(found.proposal) == {
        "maximum_from": 30,
        "maximum_to": 18,
        "current_from": 25,
        "current_to": 18,
        "maximum_reduction": 0,
    }
    assert repair(table, story, None) == found.proposal
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    assert (state.hit_points.maximum, state.hit_points.current) == (18, 18)
    assert state.model_dump(exclude=HIT_POINT_FIELDS) == invented.model_dump(
        exclude=HIT_POINT_FIELDS
    )


def reduced(state: Dnd5eCharacterState, by: int) -> Dnd5eCharacterState:
    """*state* with an effect's reduction of its maximum recorded (2b F9)."""
    assert state.hit_points is not None
    hit_points = state.hit_points.model_copy(update={"maximum_reduction": by})
    return state.model_copy(update={"hit_points": hit_points})


#: The two ways a sheet reaches the repair: its evidence is recorded and its
#: maximum is wrong, or it records none and the player supplies it.
PATHS = pytest.mark.parametrize(
    ("gains", "evidence"),
    [((LEVEL_1, FIXED), None), (None, (LEVEL_1, FIXED))],
    ids=["recorded_evidence", "missing_evidence"],
)


@PATHS
def test_a_recorded_reduction_caps_current_at_the_effective_maximum(
    table: Table,
    srd_content: Seeder,
    gains: tuple[HitPointGain, ...] | None,
    evidence: tuple[HitPointGain, ...] | None,
) -> None:
    """Stored 30 with a reduction of 10 and 25 current; the build states 18.
    The character can have 18 - 10 = 8 Hit Points, not 18."""
    old = reduced(fighter(gains, 30, current=25, level=2), 10)
    story, sheet = in_story(table, srd_content, old)
    expected = {
        "maximum_from": 30,
        "maximum_to": 18,
        "current_from": 25,
        "current_to": 8,
        "maximum_reduction": 10,
    }
    if evidence is None:
        offered = review(table, story).proposal
        assert offered is not None and vars(offered) == expected
    sent = [(e.method, e.roll) for e in evidence or ()]
    # Preview: before and after, and nothing written.
    preview = seam.run_sheet_repair(
        table.factory, story, request(1, *sent, confirm=False)
    )
    assert preview.proposal is not None
    assert preview.proposal.model_dump(exclude={"schema_version"}) == expected
    assert (preview.sheet_revision, preview.maximum_hp, preview.current_hp) == (
        1,
        30,
        25,
    )
    assert reloaded(table, sheet) == (1, old)
    # Confirmation does what the preview said.
    done = seam.run_sheet_repair(table.factory, story, request(1, *sent))
    assert done.proposal == preview.proposal
    assert (done.sheet_revision, done.maximum_hp, done.current_hp) == (2, 18, 8)
    assert done.problems == []
    # Reload: the reduction, temporary Hit Points and every other field stand.
    again = seam.read_sheet_view(table.factory, story)
    assert (again.maximum_hp, again.current_hp, again.proposal) == (18, 8, None)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and old.hit_points is not None
    assert state.hit_points == old.hit_points.model_copy(
        update={"maximum": 18, "current": 8}
    )
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert state.model_dump(exclude=HIT_POINT_FIELDS) == old.model_dump(
        exclude=HIT_POINT_FIELDS
    )


@PATHS
@pytest.mark.parametrize("reduction", [18, 25])
def test_a_reduction_that_leaves_no_hit_point_maximum_refuses_the_repair(
    table: Table,
    srd_content: Seeder,
    gains: tuple[HitPointGain, ...] | None,
    evidence: tuple[HitPointGain, ...] | None,
    reduction: int,
) -> None:
    """A corrected maximum of 18 under a reduction of 18 or more is a maximum
    of 0 or less, which the source treats as death. A sheet correction neither
    commits that death nor writes a living sheet that contradicts it."""
    old = reduced(fighter(gains, 30, current=25, level=2), reduction)
    story, sheet = in_story(table, srd_content, old)
    why = (FailureCode.INCONSISTENT, "hit_points.maximum_reduction")
    found = review(table, story)
    assert found.proposal is None
    if evidence is None:
        # No repair is on offer, and the review says why.
        assert [(f.code, f.path) for f in found.problems] == [
            (FailureCode.INCONSISTENT, "hit_points.maximum"),
            why,
        ]
    sent = [(e.method, e.roll) for e in evidence or ()]
    for confirm in (False, True):
        with pytest.raises(InvalidStateError) as caught:
            repair(table, story, evidence, confirm=confirm)
        assert [(f.code, f.path) for f in caught.value.failures] == [why]
        assert api_refused(table, story, request(1, *sent, confirm=confirm)) == (
            422,
            "validation_failed",
        )
    assert reloaded(table, sheet) == (1, old)


def test_a_repair_does_not_move_current_hit_points_alone(
    table: Table, srd_content: Seeder
) -> None:
    """A legal maximum is not repaired, whatever current Hit Points are."""
    old = reduced(fighter((LEVEL_1, FIXED), 18, current=15), 10)
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert (found.problems, found.proposal) == ((), None)
    assert refused(table, story, None) == [
        (FailureCode.INCONSISTENT, "hit_points.maximum")
    ]
    assert reloaded(table, sheet) == (1, old)


def test_a_refused_repair_writes_nothing(table: Table, srd_content: Seeder) -> None:
    old = fighter(None, 7, level=2)
    story, sheet = in_story(table, srd_content, old)
    impossible = HitPointGain(method="rolled", roll=11)
    assert refused(table, story, (LEVEL_1, impossible)) == [
        (FailureCode.BOUND_EXCEEDED, "hit_point_gains[1]")
    ]
    assert refused(table, story, (LEVEL_1,)) == [
        (FailureCode.INCONSISTENT, "hit_point_gains")
    ]
    # The level 1 amount is taken once, at character level 1.
    assert refused(table, story, (FIXED, LEVEL_1)) == [
        (FailureCode.INCONSISTENT, "hit_point_gains[0]"),
        (FailureCode.INCONSISTENT, "hit_point_gains[1]"),
    ]
    assert refused(table, story, None) == [
        (FailureCode.MISSING_STATE, "hit_point_gains")
    ]
    # A roll or turn still using the sheet is finished first.
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    with pytest.raises(AffectedEventsPendingError):
        repair(table, story, (LEVEL_1, FIXED))
    assert reloaded(table, sheet) == (1, old)
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    repair(table, story, (LEVEL_1, FIXED))
    assert reloaded(table, sheet)[0] == 2


def test_a_binding_that_states_no_rule_offers_no_repair(
    table: Table, srd_content: Seeder
) -> None:
    old = fighter(None, 99, level=2)
    story, sheet = in_story(table, srd_content, old, NO_RULE)
    found = review(table, story)
    assert [(f.code, f.path) for f in found.problems] == [
        (FailureCode.MISSING_AUTHORITY, "hit_points.maximum")
    ]
    assert (found.asks, found.proposal) == ((), None)
    assert refused(table, story, (LEVEL_1, FIXED)) == [
        (FailureCode.MISSING_AUTHORITY, "hit_points.maximum")
    ]
    assert reloaded(table, sheet) == (1, old)


def test_a_sheet_adopted_onto_a_binding_with_the_rule_is_repaired_there(
    table: Table, srd_content: Seeder
) -> None:
    """The production route to missing evidence: setup under a binding with
    no Hit Point rule stores none; the package moves on; the sheet is refused
    under its superseded binding until its player adopts the current one."""
    old = fighter(None, 12, level=2)
    story, sheet = in_story(table, srd_content, old, NO_RULE)
    assert _activate(table, _request(table, HOUSE_RULE)).status is ChangeStatus.ACTIVE
    with pytest.raises(BindingRefusedError):
        review(table, story)
    with pytest.raises(BindingRefusedError):
        repair(table, story, (LEVEL_1, FIXED))
    seeded(table, srd_content)  # the new current binding states the rule
    with table.factory() as s, s.begin():
        outcome = adoption.request_adoption(
            s,
            "character",
            sheet,
            target=current_binding(s, table.package, now=NOW),
            now=NOW,
        )
    assert outcome.status is AdoptionStatus.APPLIED
    # Adoption rebinds (a new revision) and leaves the state untouched.
    assert reloaded(table, sheet) == (2, old)
    assert [a.die for a in review(table, story).asks] == [None, "d10"]
    repair(table, story, (LEVEL_1, FIXED), revision=2)
    revision, state = reloaded(table, sheet)
    assert revision == 3 and state.hit_points is not None
    assert state.hit_points.maximum == 18
    assert review(table, story).problems == ()


def test_no_level_can_be_gained(table: Table, srd_content: Seeder) -> None:
    """The source's rule needs the Character Advancement table and an award
    of Experience Points by the GameMaster. The recorded successor states the
    table as prose and nothing awards Experience Points, so advancement is
    closed, and no path here adds a level."""
    table_component = real_index().component(
        "character_creation.level_advancement", "character_advancement"
    )
    assert table_component is not None and table_component.facts == ()
    valid = fighter((LEVEL_1,), 11)
    story, sheet = in_story(table, srd_content, valid)
    blockers = review(table, story).advancement_blockers
    assert len(blockers) == 2
    assert "Character Advancement table" in blockers[0]
    assert "cannot award their own level" in blockers[1]
    # Evidence for a level the sheet has not gained is not a way in.
    assert refused(table, story, (LEVEL_1, FIXED)) == [
        (FailureCode.INCONSISTENT, "hit_point_gains")
    ]
    assert reloaded(table, sheet) == (1, valid)


# ---------------------------------------------------------------------------
# The API seam: views and the error envelope
# ---------------------------------------------------------------------------


def request(
    revision: int, *evidence: tuple[str, int | None], confirm: bool = True
) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision,
        hit_point_evidence=(
            [RpgHitPointEvidenceDTO(method=m, roll=r) for m, r in evidence]  # type: ignore[arg-type]
            if evidence
            else None
        ),
        confirm=confirm,
    )


def api_refused(
    table: Table, story: UUID, body: RpgSheetRepairRequest
) -> tuple[int, str]:
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, body)
    return caught.value.status_code, caught.value.error.error_code.value


def test_the_view_and_a_repair_through_the_api_seam(
    table: Table, srd_content: Seeder
) -> None:
    old = fighter(None, 7, level=2)
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    assert (view.sheet_revision, view.level, view.maximum_hp) == (1, 2, 7)
    assert [(a.level, a.die) for a in view.asks] == [(1, None), (2, "d10")]
    assert [p.code for p in view.problems] == ["missing_state"]
    assert view.advancement_available is False and view.advancement_blockers
    evidence = (("level_1", None), ("rolled", 7))
    preview = seam.run_sheet_repair(
        table.factory, story, request(1, *evidence, confirm=False)
    )
    assert preview.sheet_revision == 1 and preview.maximum_hp == 7
    assert preview.proposal is not None and preview.proposal.maximum_to == 19
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, request(1, *evidence))
    assert (done.sheet_revision, done.maximum_hp, done.problems) == (2, 19, [])
    assert done.proposal == preview.proposal
    # Reload shows the repaired sheet; the repeated request is a typed conflict.
    assert seam.read_sheet_view(table.factory, story).maximum_hp == 19
    assert api_refused(table, story, request(1, *evidence)) == (
        409,
        "sheet_revision_stale",
    )
    assert api_refused(table, story, request(2)) == (422, "validation_failed")
    assert api_refused(table, story, request(2, ("rolled", None))) == (
        422,
        "validation_failed",
    )
    assert reloaded(table, sheet)[0] == 2


def test_the_seam_names_each_refusal(table: Table, srd_content: Seeder) -> None:
    old = fighter(None, 7, level=2)
    story, sheet = in_story(table, srd_content, old)
    body = request(1, ("level_1", None), ("fixed", None))
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    assert api_refused(table, story, body) == (409, "turn_in_flight")
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    # A story whose character was never accepted has nothing to review.
    with table.factory() as s, s.begin():
        bare = new_story(s)
        ensure_mode_session_state(s, bare, StoryMode.RPG)
    assert api_refused(table, bare, body) == (409, "setup_required")
    # The package moved on: the superseded binding is refused, unwritten.
    assert _activate(table, _request(table, HOUSE_RULE)).status is ChangeStatus.ACTIVE
    assert api_refused(table, story, body) == (409, "sheet_authority_unavailable")
    with pytest.raises(ApiErrorResponse) as caught:
        seam.read_sheet_view(table.factory, story)
    assert caught.value.error.error_code.value == "sheet_authority_unavailable"
    assert reloaded(table, sheet) == (1, old)
