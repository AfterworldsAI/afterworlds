"""#231 M2 S1 (OD-M2-1; party contract K-01, K-13, F-01 to F-03, F-11):
the GameMaster binds and releases a classed companion.

Owner ruling OD-M2-1: "One Sojourner directs one hero. The GM runs classed
companions with their own persistent sheets, XP and advancement." A bind
creates a new sheet validated as setup validates the hero's, records the
GameMaster's zero-HP treatment and the starting holdings, and writes nothing
when refused; a release keeps the sheet and never leaves an encounter with
a combatant nobody runs. Fixtures P-BIND-01 to P-BIND-04 and P-ZERO-01."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    Currency,
    Dnd5eCharacterState,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import (
    CompanionBindProposal,
    CompanionItem,
    CompanionReleaseProposal,
    CompanionResumeProposal,
    SubjectRef,
)
from afterworlds.models.session import CombatContext, RpgSessionState
from afterworlds.persistence.crud.session_state import create_rpg_session_state
from afterworlds.persistence.orm.character_sheet import RpgCharacterSheetBaseORM
from afterworlds.persistence.orm.dnd5e_state import (
    Dnd5eCharacterStateORM,
    Dnd5eItemInstanceORM,
    RpgCompanionEventORM,
)
from afterworlds.pipeline.rpg import (
    fighting_style,
    mastery_legality,
    rerolls,
    starting_equipment,
)
from afterworlds.pipeline.rpg.damage import _as_character
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table, new_character, new_story
from tests.services.dnd5e_state.test_holdings import _servant
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter, seeded

Seeder = Callable[..., None]
LONGSWORD = "equipment.weapons.longsword"
DEFENSE = (
    "fighting_style:classes.fighter.fighting_style:fighting_style:feat:feats.defense"
)


def _story(table: Table, srd_content: Seeder) -> tuple[UUID, UUID]:
    """A story with its hero (Ilse, a legal Fighter 1, the session's)."""
    seeded(table, srd_content)
    with table.factory() as s, s.begin():
        story = new_story(s)
        hero = new_character(s, story)
        character_service.create_character(
            s, hero, table.package, fighter((LEVEL_1,), 11), now=NOW
        )
        create_rpg_session_state(
            s,
            RpgSessionState(
                story_id=story,
                character_sheet_id=hero,
                dice_handling=DiceHandling.AI_ROLLS,
                active_quests=[],
                combat_context=CombatContext(),
            ),
        )
    return story, hero


def _resume(table: Table, story: UUID, sheet: UUID) -> None:
    with table.factory() as s, s.begin():
        companions.resume(
            s,
            story,
            CompanionResumeProposal(
                subject=SubjectRef(kind="character", subject_id=sheet),
                reason="back from the coast",
            ),
            turn_id=uuid4(),
            now=NOW,
        )


def _release_one(table: Table, story: UUID, sheet: UUID) -> None:
    with table.factory() as s, s.begin():
        companions.release(
            s,
            story,
            CompanionReleaseProposal(
                subject=SubjectRef(kind="character", subject_id=sheet),
                reason="parts ways",
            ),
            turn_id=uuid4(),
            now=NOW,
        )


def _proposal(maximum: int = 11, **updates: object) -> CompanionBindProposal:
    """A legal bind: where the selected release types the sheet's starting
    equipment (C28), the GameMaster takes each source's all-gold option and
    buys one wielded Longsword, the sheet's coins being exactly the change
    (as ``m2_owner_play._bind`` judges it); untyped, the stated Longsword."""
    fields: dict[str, object] = {
        "name": "Tamsin",
        "sheet": fighter((LEVEL_1,), maximum).model_dump(mode="json"),
        "zero_hit_point_treatment": "character",
        "holdings": (CompanionItem(record_key=LONGSWORD, equipped=True),),
        "picks": (DEFENSE,),  # the builder's Fighter leaves its style open
        "reason": "Tamsin signs on at the waystation",
        **updates,
    }
    if "starting_equipment" not in updates:
        sword = {"record_key": LONGSWORD}
        state, choice = all_gold(
            Dnd5eCharacterState.model_validate(fields["sheet"]), (sword,)
        )
        if choice is not None:
            fields["sheet"] = state.model_dump(mode="json")
            fields["starting_equipment"] = choice | {"equipped": [sword]}
    return CompanionBindProposal.model_validate(fields)


def all_gold(
    state: Dnd5eCharacterState, purchases: tuple[dict[str, object], ...] = ()
) -> tuple[Dnd5eCharacterState, dict[str, object] | None]:
    """A legal starting-equipment choice under the selected release: each
    source's all-gold option and *purchases*, *state*'s coins the exact
    change (as ``m2_owner_play._bind`` judges it); ``None`` untyped."""
    typed = starting_equipment.typed(real_index(), state)
    if not typed:
        return state, None
    choice: dict[str, object] = {
        "options": {
            source: next(o.label for o in fact.options if not o.items)
            for source, fact in typed.items()
        },
        "purchases": list(purchases),
    }
    judged = starting_equipment.judge(real_index(), state, choice, ask=True)
    coins = {Currency.GP: int(judged.funds_gp or 0)}
    return state.model_copy(update={"currency": coins}), choice


def _bind(table: Table, story: UUID, proposal: CompanionBindProposal) -> UUID:
    with table.factory() as s, s.begin():
        return companions.bind(
            s, story, table.package, proposal, turn_id=uuid4(), now=NOW
        )


def _counts(table: Table, story: UUID) -> tuple[int, ...]:
    with table.factory() as s:
        return tuple(
            s.execute(
                sa.select(sa.func.count())
                .select_from(t)
                .where(t.story_id == str(story))
            ).scalar_one()
            for t in (
                RpgCharacterSheetBaseORM,
                Dnd5eCharacterStateORM,
                Dnd5eItemInstanceORM,
                RpgCompanionEventORM,
            )
        )


def test_a_legal_companion_binds_with_its_treatment_and_holdings(
    table: Table, srd_content: Seeder
) -> None:
    """P-BIND-01: a new sheet under the story's binding, one ``bound``
    event, its holdings; the hero and its revision are untouched."""
    story, hero = _story(table, srd_content)
    with table.factory() as s:
        hero_revision = character_service.read_character(s, hero).revision
    sheet = _bind(table, story, _proposal())
    with table.factory() as s:
        found = companions.open_companions(s, story)
        loaded = load_turn_character(s, sheet, now=NOW)
        hero_after = load_turn_character(s, hero, now=NOW)
    assert list(found) == [sheet] and found[sheet].label == "Tamsin"
    assert loaded.stored.story_id == story and loaded.ready
    assert loaded.stored.state.hit_points is not None
    assert loaded.stored.state.hit_points.maximum == 11
    assert [i.record_key for i in loaded.items] == [LONGSWORD]
    assert loaded.zero_hit_point_treatment is not None
    assert _as_character(loaded) is True  # 'like a character': death saves
    assert hero_after.zero_hit_point_treatment is None and _as_character(hero_after)
    assert hero_after.stored.revision == hero_revision
    assert _counts(table, story) == (2, 2, 1, 1)


def test_only_the_hero_is_offered_a_heroic_inspiration_reroll(
    table: Table, srd_content: Seeder
) -> None:
    """A-48 (K-15, P-HI-02 b): a companion bound holding Heroic Inspiration
    keeps it and is offered no reroll; the hero holding it is."""
    story, hero = _story(table, srd_content)
    held = fighter((LEVEL_1,), 11).model_copy(update={"heroic_inspiration": True})
    sheet = _bind(table, story, _proposal(sheet=held.model_dump(mode="json")))
    with table.factory() as s:
        companion = load_turn_character(s, sheet, now=NOW)
        hero_turn = load_turn_character(s, hero, now=NOW)
    assert rerolls.holder_of(companion) is not None  # it holds the flag
    key = ("character", str(sheet))
    assert rerolls.holders(hero_turn, {key: companion}) == {}
    inspired = replace(
        hero_turn,
        stored=replace(
            hero_turn.stored,
            state=hero_turn.stored.state.model_copy(
                update={"heroic_inspiration": True}
            ),
        ),
    )
    found = rerolls.holders(inspired, {key: companion})
    assert list(found) == [("character", str(hero))]
    assert companion.stored.state.heroic_inspiration is True


def test_a_monster_treatment_drops_a_companion_without_death_saves(
    table: Table, srd_content: Seeder
) -> None:
    """P-ZERO-01 (A-33): the recorded treatment, read with the character,
    decides; an unregistered sheet keeps today's character rule."""
    story, _ = _story(table, srd_content)
    sheet = _bind(table, story, _proposal(zero_hit_point_treatment="monster"))
    with table.factory() as s, s.begin():
        other = new_character(s, story, "Bram")
        character_service.create_character(
            s, other, table.package, fighter((LEVEL_1,), 11), now=NOW
        )
    with table.factory() as s:
        assert _as_character(load_turn_character(s, sheet, now=NOW)) is False
        assert _as_character(load_turn_character(s, other, now=NOW)) is True


def test_no_treatment_is_refused_by_the_schema() -> None:
    """K-13: no default treatment."""
    with pytest.raises(ValueError, match="zero_hit_point_treatment"):
        _proposal(zero_hit_point_treatment=None)


def test_an_illegal_maximum_is_refused_and_the_corrected_one_binds(
    table: Table, srd_content: Seeder
) -> None:
    """P-BIND-02: HP max 12 for a Fighter 1 with Constitution 13 is refused
    with the problem named and nothing written; 11 binds."""
    story, _ = _story(table, srd_content)
    before = _counts(table, story)
    with pytest.raises(companions.CompanionRefused) as refused:
        _bind(table, story, _proposal(maximum=12))
    assert any("hit_points" in p for p in refused.value.problems), refused.value
    assert _counts(table, story) == before
    _bind(table, story, _proposal())
    assert _counts(table, story) == (2, 2, 1, 1)


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("Ilse", "the hero's name"),
        (" ilse ", "the hero's name"),
        ("Tamsin", "already labels a companion"),
        (" TAMSIN", "already labels a companion"),
    ],
)
def test_a_bind_refuses_hero_impersonation_and_an_ambiguous_party_label(
    table: Table, srd_content: Seeder, name: str, why: str
) -> None:
    """P-BIND-03/04: the hero's name, or an open companion's label, is
    refused and nothing is written."""
    story, _ = _story(table, srd_content)
    _bind(table, story, _proposal())
    before = _counts(table, story)
    with pytest.raises(companions.CompanionRefused, match=why):
        _bind(table, story, _proposal(name=name))
    assert _counts(table, story) == before


def test_ordinary_names_repeat_outside_the_party_and_reveal_nothing(
    table: Table, srd_content: Seeder
) -> None:
    """Distinct characters may share an ordinary name: an unregistered
    sheet's, a creature's (hidden from the Sojourner or not) and a released
    companion's name never block a new companion, which is a new sheet."""
    story, _ = _story(table, srd_content)
    released = _bind(table, story, _proposal(name="Bram"))
    _release_one(table, story, released)
    with table.factory() as s, s.begin():
        new_character(s, story, "Corin")
        character_service.create_creature(
            s, story, "Dara", table.package, _servant(), now=NOW
        )
    for name in ("Bram", "Corin", "Dara"):
        sheet = _bind(table, story, _proposal(name=name))
        assert sheet != released
    with table.factory() as s:
        labels = sorted(c.label for c in companions.open_companions(s, story).values())
    assert labels == ["Bram", "Corin", "Dara"]


def test_a_released_companion_resumes_by_exact_id_with_its_own_record(
    table: Table, srd_content: Seeder
) -> None:
    """A return is by the same sheet id: same XP, gear, treatment and
    history; no sheet, item or grant is created."""
    story, _ = _story(table, srd_content)
    sheet = _bind(table, story, _proposal(zero_hit_point_treatment="monster"))
    _release_one(table, story, sheet)
    with table.factory() as s:
        before = character_service.read_character(s, sheet)
    counts = _counts(table, story)
    _resume(table, story, sheet)
    with table.factory() as s:
        (found,) = companions.open_companions(s, story).values()
        after = load_turn_character(s, sheet, now=NOW)
        events = s.scalars(
            sa.select(RpgCompanionEventORM.kind)
            .where(RpgCompanionEventORM.sheet_id == str(sheet))
            .order_by(RpgCompanionEventORM.sequence)
        ).all()
    assert found.sheet_id == sheet and found.label == "Tamsin"
    assert _as_character(after) is False  # the treatment it was bound with
    assert after.stored.revision == before.revision
    assert after.stored.state == before.state  # its XP, nothing granted
    assert [i.record_key for i in after.items] == [LONGSWORD]
    assert events == ["bound", "released", "bound"]
    assert _counts(table, story)[:3] == counts[:3]


def test_resume_refuses_open_hero_foreign_unknown_and_ambiguous_ids(
    table: Table, srd_content: Seeder
) -> None:
    story, hero = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())
    with table.factory() as s, s.begin():
        other_story = new_story(s)
        other_hero = new_character(s, other_story)

    def problems(target: UUID, kind: str = "character") -> list[str]:
        with table.factory() as s:
            return companions.resume_problems(
                s,
                story,
                CompanionResumeProposal(
                    subject=SubjectRef(kind=kind, subject_id=target),  # type: ignore[arg-type]
                    reason="returns",
                ),
                now=NOW,
            )

    assert problems(sheet) == ["Tamsin is already in the party"]
    for target in (hero, uuid4(), other_hero):
        assert problems(target) == [companions.NOT_A_COMPANION]
    assert problems(sheet, "creature") == [companions.NOT_A_COMPANION]
    _release_one(table, story, sheet)
    _bind(table, story, _proposal())  # a new, different Tamsin now in the party
    (ambiguous,) = problems(sheet)
    assert "already labels a companion" in ambiguous
    assert other_story != story


def test_an_open_fighting_style_is_refused_with_its_keys_and_bound_once_picked(
    table: Table, srd_content: Seeder
) -> None:
    """A choice setup would leave for the Sojourner's sheet has no player
    route for a companion: the bind is refused and lists the option keys,
    writing nothing; the GameMaster's pick binds it."""
    story, _ = _story(table, srd_content)
    (offered,) = fighting_style.choices(real_index(), fighter((LEVEL_1,), 11))
    before = _counts(table, story)
    with pytest.raises(companions.CompanionRefused) as refused:
        _bind(table, story, _proposal(picks=()))
    (listed,) = [p for p in refused.value.problems if p.startswith("open choice")]
    assert all(o.key in listed for o in offered.options)
    assert _counts(table, story) == before
    sheet = _bind(table, story, _proposal(picks=(DEFENSE,)))
    with table.factory() as s:
        state = character_service.read_character(s, sheet).state
    assert not fighting_style.choices(real_index(), state)
    assert not mastery_legality.choices(real_index(), state)


@pytest.mark.parametrize("cls", ["classes.paladin", "classes.ranger"])
def test_a_paladin_or_ranger_binds_with_its_spells_deferred(
    table: Table, srd_content: Seeder, cls: str
) -> None:
    """Spell access recorded explicitly (here: none yet) is not an open build
    choice: casting is M3 and refuses where it is attempted, so the bind is
    not refused. Spell access left unrecorded is ``missing_state`` and is
    refused (readiness), like any other unresolved state."""
    story, _ = _story(table, srd_content)
    state = legal_character(real_index(), cls, 1, hit_die=DieSize.D10).model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(current=11, maximum=11, temporary=0),
            # The builder's default cantrip is a Wizard's; neither class has one.
            "spell_access": (),
        }
    )
    picks = tuple(
        o.key
        for c in (
            *mastery_legality.choices(real_index(), state),
            *fighting_style.choices(real_index(), state),
        )
        for o in c.options[: c.remaining]
    )
    proposal = _proposal(sheet=state.model_dump(mode="json"), picks=picks)
    with table.factory() as s:
        _, problems = companions.judge(s, story, table.package, proposal, now=NOW)
    assert problems == [], problems
    sheet = _bind(table, story, proposal)
    with table.factory() as s:
        assert load_turn_character(s, sheet, now=NOW).ready


def test_an_unknown_pick_is_refused(table: Table, srd_content: Seeder) -> None:
    story, _ = _story(table, srd_content)
    with pytest.raises(companions.CompanionRefused, match="not an option key"):
        _bind(table, story, _proposal(picks=(DEFENSE, "anything:else")))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("heroic_warrior_hidden_turn", "decline"),
        ("sneak_attack_hidden_hit", "apply"),
        ("tactical_mind_hidden_fail", "spend"),
        ("uncanny_metabolism_hidden_initiative", "use"),
        ("alert_hidden_initiative", "take_higher"),
        ("savage_attacker_hidden_hit", "use"),
    ],
)
def test_a_sojourner_preference_on_a_companion_sheet_is_refused(
    table: Table, srd_content: Seeder, field: str, value: str
) -> None:
    """A-07: no Sojourner standing preference on a companion's sheet, by
    the one shared list (``rpg_setup.PLAYER_PREFERENCES``)."""
    story, _ = _story(table, srd_content)
    sheet = fighter((LEVEL_1,), 11).model_copy(update={field: value})
    with pytest.raises(companions.CompanionRefused) as refused:
        _bind(table, story, _proposal(sheet=sheet.model_dump(mode="json")))
    assert f"{field} is a standing preference" in str(refused.value)


def test_release_keeps_the_sheet_and_refuses_non_companions_alike(
    table: Table, srd_content: Seeder
) -> None:
    """P-BIND-03: the hero, an unknown id and a released companion get the
    same text; a creature kind is refused; release keeps sheet and history."""
    story, hero = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())

    def _release(ref: SubjectRef) -> None:
        with table.factory() as s, s.begin():
            companions.release(
                s,
                story,
                CompanionReleaseProposal(subject=ref, reason="parts ways"),
                turn_id=uuid4(),
                now=NOW,
            )

    for ref in (
        SubjectRef(kind="character", subject_id=hero),
        SubjectRef(kind="character", subject_id=uuid4()),
        SubjectRef(kind="creature", subject_id=sheet),
    ):
        with pytest.raises(companions.CompanionRefused) as refused:
            _release(ref)
        assert refused.value.problems == [companions.NOT_A_COMPANION]
    _release(SubjectRef(kind="character", subject_id=sheet))
    with pytest.raises(companions.CompanionRefused):
        _release(SubjectRef(kind="character", subject_id=sheet))
    with table.factory() as s:
        assert companions.open_companions(s, story) == {}
        assert character_service.read_character(s, sheet).state.hit_points
        assert load_turn_character(s, sheet, now=NOW).zero_hit_point_treatment is None
    assert _counts(table, story) == (2, 2, 1, 2)


def test_release_is_refused_while_the_companion_is_in_the_encounter(
    table: Table, srd_content: Seeder
) -> None:
    """A release never orphans a tracked encounter's combatant."""
    story, hero = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())
    order = tuple(
        InitiativeEntry(
            subject=SubjectReference(kind="character", subject_id=s), total=t
        )
        for s, t in ((hero, 12), (sheet, 9))
    )
    with table.factory() as s, s.begin():
        read = coordination.read(s, story)
        doc, edge = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        coordination.commit(s, read, doc, (edge,), turn_id=uuid4(), now=NOW)
    release = CompanionReleaseProposal(
        subject=SubjectRef(kind="character", subject_id=sheet), reason="leaves"
    )
    with table.factory() as s:
        (problem,) = companions.release_problems(s, story, release)
    assert "Tamsin is in the tracked encounter" in problem
