"""#231 M2 (A-24, A-25, A-28, A-29): an encounter settlement credits every
character helper, the hero and each open classed companion, in the Turn's
transaction, each by its own revision compare-and-swap with its own
``awarded`` event, or writes nothing.

The settlement's proof (``encounter_rewards.encounter_settlement``) is
proved elsewhere; here it is fixed, so only the crediting is under test.
"""

from __future__ import annotations

import dataclasses
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.models.rpg import CompanionAdvanceProposal, ExperienceAwardProposal
from afterworlds.persistence.orm.dnd5e_state import (
    RpgSheetAdvancementORM,
    RpgXpSettlementORM,
    RpgXpShareORM,
)
from afterworlds.pipeline.rpg import encounter_rewards
from afterworlds.services import companions, rpg_sheet
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.errors import StaleRevisionError
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import (
    Seeder,
    _bind,
    _proposal,
    _release_one,
    _resume,
    _story,
)


def _settlement(hero: UUID, companion: UUID) -> encounter_rewards.EncounterSettlement:
    claim = ExperienceAwardProposal.model_construct(
        basis="creatures", reason="the wolves are dead", defeated=[], helpers=[]
    )
    helpers = tuple(sorted((("character", hero), ("character", companion)), key=str))
    return encounter_rewards.EncounterSettlement(
        encounter_id=uuid4(),
        rewards=(),
        helpers=helpers,  # type: ignore[arg-type]
        pool=101,
        share=50,
        claim=claim,
        record={"schema": 1},
    )


def _revision(table: Table, sheet: UUID) -> tuple[int, int | None]:
    with table.factory() as s:
        stored = character_service.read_character(s, sheet)
        return stored.revision, stored.state.experience_points


def _award(
    table: Table,
    story: UUID,
    settlement: encounter_rewards.EncounterSettlement,
    companions: tuple[tuple[UUID, int], ...],
    *,
    revision: int,
    turn: UUID,
) -> None:
    with table.factory() as s, s.begin():
        rpg_sheet.award_experience(
            s,
            story,
            rpg_sheet.ExperienceAward(
                amount=settlement.share,
                reason="the wolves are dead",
                settlement=settlement,
                companions=companions,
            ),
            turn_id=turn,
            expected_revision=revision,
            now=NOW,
        )


def _written(table: Table, story: UUID) -> tuple[int, int, int]:
    with table.factory() as s:
        return tuple(  # type: ignore[return-value]
            s.execute(
                sa.select(sa.func.count())
                .select_from(t)
                .where(t.story_id == str(story))
            ).scalar_one()
            for t in (RpgSheetAdvancementORM, RpgXpSettlementORM, RpgXpShareORM)
        )


@pytest.fixture
def party(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> tuple[UUID, UUID, UUID, encounter_rewards.EncounterSettlement]:
    story, hero = _story(table, srd_content)
    companion = _bind(table, story, _proposal())
    settlement = _settlement(hero, companion)
    monkeypatch.setattr(
        encounter_rewards,
        "encounter_settlement",
        lambda *_a, **_k: settlement,
    )
    return story, hero, companion, settlement


def test_one_turn_credits_the_hero_and_a_companion_each_with_its_own_event(
    table: Table,
    party: tuple[UUID, UUID, UUID, encounter_rewards.EncounterSettlement],
) -> None:
    story, hero, companion, settlement = party
    (hero_rev, hero_xp), (comp_rev, comp_xp) = (
        _revision(table, hero),
        _revision(table, companion),
    )
    turn = uuid4()
    _award(
        table, story, settlement, ((companion, comp_rev),), revision=hero_rev, turn=turn
    )

    assert _revision(table, hero) == (hero_rev + 1, (hero_xp or 0) + 50)
    assert _revision(table, companion) == (comp_rev + 1, (comp_xp or 0) + 50)
    with table.factory() as s:
        events = {
            r.sheet_id: r
            for r in s.scalars(
                sa.select(RpgSheetAdvancementORM).where(
                    RpgSheetAdvancementORM.turn_id == str(turn)
                )
            )
        }
        assert set(events) == {str(hero), str(companion)}
        assert {e.kind for e in events.values()} == {"awarded"}
        assert {e.payload["amount"] for e in events.values()} == {50}
        shares = {
            r.sheet_id: r.event_id
            for r in s.scalars(
                sa.select(RpgXpShareORM).where(RpgXpShareORM.story_id == str(story))
            )
        }
        # Each share names its own sheet's event.
        assert shares == {k: e.event_id for k, e in events.items()}


def _advance(sheet: UUID, **update: object) -> CompanionAdvanceProposal:
    return CompanionAdvanceProposal.model_validate(
        {
            "subject": {"kind": "character", "subject_id": str(sheet)},
            "class_record_key": "classes.fighter",
            "hit_points": "fixed",
            "reason": "Tamsin learns from the fight",
            **update,
        }
    )


def test_the_gamemaster_advances_a_companion_on_its_own_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """K-10 (A-26, A-27): the level is validated as the hero's is, written
    on the revision read, with one ``advanced`` event naming the Turn; the
    hero is untouched. Not enough XP, a stale revision, or the hero named
    refuse and write nothing."""
    story, hero = _story(table, srd_content)
    companion = _bind(table, story, _proposal())
    with table.factory() as s, s.begin():
        # Earned since it joined (the award path is proved above).
        stored = character_service.read_character(s, companion)
        rpg_sheet.revise_character(
            s,
            companion,
            stored.state.model_copy(update={"experience_points": 300}),
            expected_revision=stored.revision,
            now=NOW,
        )
    poor = _bind(
        table,
        story,
        _proposal(name="Wren", reason="Wren signs on too"),
    )
    hero_before = _revision(table, hero)
    with table.factory() as s:
        assert companions.advance_problems(s, story, _advance(companion), now=NOW) == []
        assert companions.advance_problems(s, story, _advance(poor), now=NOW)
        assert companions.advance_problems(s, story, _advance(hero), now=NOW) == [
            companions.NOT_A_COMPANION
        ]
    revision, _ = _revision(table, companion)
    before = _written(table, story)
    with pytest.raises(StaleRevisionError), table.factory() as s, s.begin():
        companions.advance(
            s,
            story,
            _advance(companion),
            expected_revision=revision - 1,
            turn_id=uuid4(),
            dice=None,
            now=NOW,
        )
    assert _written(table, story) == before
    turn = uuid4()
    with table.factory() as s, s.begin():
        companions.advance(
            s,
            story,
            _advance(companion),
            expected_revision=revision,
            turn_id=turn,
            dice=None,
            now=NOW,
        )
    with table.factory() as s:
        state = character_service.read_character(s, companion).state
        [event] = s.scalars(
            sa.select(RpgSheetAdvancementORM).where(
                RpgSheetAdvancementORM.turn_id == str(turn)
            )
        ).all()
    assert len(state.level_history or ()) == 2
    assert (event.kind, event.sheet_id) == ("advanced", str(companion))
    assert event.payload["decided"] == "gamemaster"
    assert _revision(table, hero) == hero_before


def test_a_companion_progresses_through_encounters_and_returns_as_it_was(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two encounters' shares reach Level 2's 300 XP; the GameMaster
    advances it; released and resumed by its exact id, the companion
    reloads with that XP and level history, granted nothing new."""
    story, hero = _story(table, srd_content)
    companion = _bind(table, story, _proposal())
    for _ in range(2):
        settlement = dataclasses.replace(_settlement(hero, companion), share=150)
        monkeypatch.setattr(
            encounter_rewards, "encounter_settlement", lambda *_a, s=settlement, **_k: s
        )
        (hero_rev, _), (comp_rev, _) = (
            _revision(table, hero),
            _revision(table, companion),
        )
        _award(
            table,
            story,
            settlement,
            ((companion, comp_rev),),
            revision=hero_rev,
            turn=uuid4(),
        )
    revision, xp = _revision(table, companion)
    assert xp == 300
    with table.factory() as s:
        assert companions.advance_problems(s, story, _advance(companion), now=NOW) == []
    with table.factory() as s, s.begin():
        companions.advance(
            s,
            story,
            _advance(companion),
            expected_revision=revision,
            turn_id=uuid4(),
            dice=None,
            now=NOW,
        )
    with table.factory() as s:
        advanced = character_service.read_character(s, companion).state
    _release_one(table, story, companion)
    _resume(table, story, companion)
    with table.factory() as s:
        back = character_service.read_character(s, companion).state
        assert companions.companion_of(s, companion) is not None
    assert back == advanced
    assert back.experience_points == 300 and len(back.level_history or ()) == 2


@pytest.mark.parametrize("case", ["stale", "unread", "released"])
def test_a_companion_share_that_cannot_be_credited_writes_nothing(
    table: Table,
    party: tuple[UUID, UUID, UUID, encounter_rewards.EncounterSettlement],
    case: str,
) -> None:
    story, hero, companion, settlement = party
    hero_rev, _ = _revision(table, hero)
    comp_rev, _ = _revision(table, companion)
    read: tuple[tuple[UUID, int], ...] = ((companion, comp_rev),)
    if case == "stale":
        read = ((companion, comp_rev - 1),)
    elif case == "unread":
        read = ()
    else:
        _release_one(table, story, companion)
    before = _written(table, story), _revision(table, hero), _revision(table, companion)

    with pytest.raises(StaleRevisionError):
        _award(table, story, settlement, read, revision=hero_rev, turn=uuid4())

    assert (
        _written(table, story),
        _revision(table, hero),
        _revision(table, companion),
    ) == before
