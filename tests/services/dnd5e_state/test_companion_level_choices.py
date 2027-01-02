"""#231 M2 (K-06, K-10; Codex finding on ``CompanionAdvanceProposal``): the
GameMaster makes, with a companion's level, every choice the hero's sheet
would ask afterwards: a level 4 Ability Score Improvement and its increase,
a further Weapon Mastery kind, Deft Explorer's Expertise.

Before this, a Fighter companion was refused level 4 (its fourth mastery
kind had no field, and the gate refuses a level the 2b validator would)
and no level 4 feat could be made, so no companion could reach level 5.
Each refusal below writes nothing and draws no die; the legal route is
validated as the hero's (AC2), with the maximum recomputed for a
Constitution increase, and survives a reload.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DieSize,
    Skill,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPoints
from afterworlds.models.rpg import CompanionAdvanceProposal
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.rpg import (
    advancement,
    armor_class_legality,
    feat_legality,
    fighting_style,
    grants,
    mastery_legality,
    proficiency_legality,
    sheet_legality,
)
from afterworlds.services import companions, rpg_sheet
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    InvalidStateError,
    StaleRevisionError,
)
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
)
from tests.services.dnd5e_state.test_companion_bind import (
    Seeder,
    _bind,
    _counts,
    _proposal,
    _story,
)
from tests.services.dnd5e_state.test_primal_knowledge_exchange import PRIMAL
from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
    key as primal_key,
)
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1

FIGHTER = "classes.fighter"
RANGER = "classes.ranger"
ASI = "feats.ability_score_improvement"


class _Dice:
    """The server's dice, recording every draw."""

    def __init__(self, face: int = 4) -> None:
        self.face = face
        self.drawn: list[str] = []

    def roll(self, expression: str) -> Any:
        self.drawn.append(expression)
        face = self.face

        class _Result:
            chosen = face

        return _Result()


def _level(
    sheet: UUID, cls: str = FIGHTER, hit_points: str = "fixed", **kw: object
) -> CompanionAdvanceProposal:
    return CompanionAdvanceProposal.model_validate(
        {
            "subject": {"kind": "character", "subject_id": str(sheet)},
            "class_record_key": cls,
            "hit_points": hit_points,
            "reason": "learns from the road",
            **kw,
        }
    )


def _read(table: Table, sheet: UUID) -> tuple[int, Dnd5eCharacterState]:
    with table.factory() as s:
        stored = character_service.read_character(s, sheet)
        return stored.revision, stored.state


def _with_xp(table: Table, sheet: UUID, xp: int) -> None:
    with table.factory() as s, s.begin():
        stored = character_service.read_character(s, sheet)
        rpg_sheet.revise_character(
            s,
            sheet,
            stored.state.model_copy(update={"experience_points": xp}),
            expected_revision=stored.revision,
            now=NOW,
        )


def _gain(
    table: Table,
    story: UUID,
    proposal: CompanionAdvanceProposal,
    dice: Any = None,
    revision: int | None = None,
) -> rpg_sheet.LevelGain:
    with table.factory() as s, s.begin():
        read = character_service.read_character(s, proposal.subject.subject_id)
        return companions.advance(  # type: ignore[no-any-return]
            s,
            story,
            proposal,
            expected_revision=read.revision if revision is None else revision,
            turn_id=uuid4(),
            dice=dice,
            now=NOW,
        )


def _writes(table: Table, story: UUID, sheet: UUID) -> tuple[object, ...]:
    with table.factory() as s:
        events = s.execute(
            sa.select(sa.func.count())
            .select_from(RpgSheetAdvancementORM)
            .where(RpgSheetAdvancementORM.story_id == str(story))
        ).scalar_one()
    return (*_counts(table, story), events, _read(table, sheet)[0])


def _con_mod(index: Any, state: Dnd5eCharacterState) -> int:
    score, _ = grants.ability_score(index, state, AbilityScore.CONSTITUTION)
    return (score - 10) // 2


def _fighter_at_3(table: Table, srd_content: Seeder) -> tuple[UUID, UUID]:
    story, _ = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())
    _with_xp(table, sheet, 6500)
    _gain(table, story, _level(sheet))
    _gain(table, story, _level(sheet, subclass="classes.fighter.champion"))
    assert len(_read(table, sheet)[1].level_history or ()) == 3
    return story, sheet


def _level_4_keys(index: Any, state: Dnd5eCharacterState) -> tuple[str, str, str]:
    """The GameMaster's level-4 picks, read off what the gain offers: the
    Ability Score Improvement feat, an increase that raises the
    Constitution modifier, and one more Weapon Mastery kind."""
    four = advancement.gained_state(index, state, FIGHTER, rpg_sheet.FIXED_GAIN)
    (feat,) = feat_legality.choices(index, four)
    take = next(o.key for o in feat.options if o.key.endswith(f":{ASI}"))
    taken, _ = feat_legality.edited(index, four, (take,), ())
    (increase,) = feat_legality.choices(index, taken)
    before = _con_mod(index, taken)
    raise_ = next(
        o.key
        for o in increase.options
        if "constitution" in o.key
        and _con_mod(index, feat_legality.edited(index, taken, (o.key,), ())[0])
        == before + 1
    )
    (kind,) = mastery_legality.choices(index, four)
    return take, raise_, kind.options[0].key


def test_a_fighter_companion_reaches_level_5_by_the_gamemasters_picks(
    table: Table, srd_content: Seeder
) -> None:
    """Level 4 takes the Ability Score Improvement, a Constitution increase
    and a fourth mastery kind in one proposal; the maximum is the build's
    (every level's Constitution modifier moves, ``sheet_legality``); the
    ``advanced`` event records the picks; level 5 then follows. A reload
    reads the same legal, ready sheet."""
    story, sheet = _fighter_at_3(table, srd_content)
    index = real_index()
    _, three = _read(table, sheet)
    assert three.hit_points is not None
    m3 = _con_mod(index, three)
    # Fighter: d10 at level 1, the fixed 6 at each later level.
    assert three.hit_points.maximum == 10 + 6 * 2 + 3 * m3
    picks = _level_4_keys(index, three)
    gained = _gain(table, story, _level(sheet, picks=picks))
    _, four = _read(table, sheet)
    m4 = _con_mod(index, four)
    assert m4 == m3 + 1
    assert four.hit_points is not None
    assert sheet_legality.stated_maximum(index, four)[0] == four.hit_points.maximum
    assert gained.maximum_to == 10 + 6 * 3 + 4 * m4 == four.hit_points.maximum
    assert [f.feat_record_key for f in four.feats or ()][-1] == ASI
    assert not feat_legality.choices(index, four)
    assert not mastery_legality.choices(index, four)
    with table.factory() as s:
        event = s.scalars(
            sa.select(RpgSheetAdvancementORM)
            .where(
                RpgSheetAdvancementORM.sheet_id == str(sheet),
                RpgSheetAdvancementORM.kind == "advanced",
            )
            .order_by(RpgSheetAdvancementORM.recorded_at.desc())
        ).all()
    level_4 = next(e for e in event if e.payload["level"] == 4)
    assert level_4.payload["gamemaster_picks"] == list(picks)
    assert level_4.payload["decided"] == "gamemaster"
    assert "feats" in level_4.payload["after"]
    assert "ability_adjustments" in level_4.payload["after"]

    _gain(table, story, _level(sheet))  # level 5: nothing left to pick
    with table.factory() as s:  # reload: a fresh session
        five = character_service.read_character(s, sheet).state
        assert load_turn_character(s, sheet, now=NOW).ready
    assert len(five.level_history or ()) == 5
    assert five.hit_points is not None
    assert five.hit_points.maximum == 10 + 6 * 4 + 5 * m4
    assert validation.validate_character(index, five) == ()
    assert validation.character_readiness(index, five) == ()
    assert rpg_sheet.advancement_blockers(index, five) != ()  # 14,000 XP not met


def test_missing_partial_invented_or_stale_picks_write_nothing_and_roll_no_die(
    table: Table, srd_content: Seeder
) -> None:
    """Every refusal comes before the die and writes nothing: no picks (the
    refusal lists the keys), the feat without its increase, a key no choice
    offers, a stale revision. A rolled level with every pick draws exactly
    one die, after validation."""
    story, sheet = _fighter_at_3(table, srd_content)
    index = real_index()
    revision, three = _read(table, sheet)
    take, raise_, kind = _level_4_keys(index, three)
    before = _writes(table, story, sheet)
    dice = _Dice()
    with table.factory() as s:
        (listed,) = [
            p
            for p in companions.advance_problems(s, story, _level(sheet), now=NOW)
            if "feat" in p
        ]
    assert take in listed
    # The increase is offered only once the feat is taken: the GM learns its
    # keys from the refusal of the partial proposal, through the same route.
    with table.factory() as s:
        partial = companions.advance_problems(
            s, story, _level(sheet, picks=(take, kind)), now=NOW
        )
    assert any(raise_ in p for p in partial)
    four = advancement.gained_state(index, three, FIGHTER, rpg_sheet.FIXED_GAIN)
    (mastery,) = mastery_legality.choices(index, four)
    surplus = next(o.key for o in mastery.options if o.key != kind)
    invented = kind.rsplit(":", 1)[0] + ":equipment.weapons.not_a_weapon"
    complete = (take, raise_, kind)
    for picks in (
        (),
        (take, kind),
        (take, raise_),
        (take, raise_, invented),
        (*complete, surplus),  # one kind more than the level gives
        (*complete, invented),
        (*complete, "skill_proficiencies:not-a-grant"),  # no prefix, no grant
    ):
        with pytest.raises(InvalidStateError):
            _gain(
                table,
                story,
                _level(sheet, "classes.fighter", "rolled", picks=picks),
                dice,
            )
        assert _writes(table, story, sheet) == before
    with pytest.raises(StaleRevisionError):
        _gain(
            table,
            story,
            _level(sheet, hit_points="rolled", picks=(take, raise_, kind)),
            dice,
            revision=revision - 1,
        )
    assert _writes(table, story, sheet) == before
    assert dice.drawn == []
    _gain(
        table,
        story,
        _level(sheet, hit_points="rolled", picks=(take, raise_, kind)),
        dice,
    )
    assert dice.drawn == ["1d10"]
    _, four = _read(table, sheet)
    assert four.hit_points is not None
    assert sheet_legality.stated_maximum(index, four)[0] == four.hit_points.maximum
    assert validation.validate_character(index, four) == ()
    # Stale picks: level 4's keys replayed at level 5 are refused, no die.
    after_four = _writes(table, story, sheet)
    with pytest.raises(InvalidStateError):
        _gain(table, story, _level(sheet, hit_points="rolled", picks=complete), dice)
    assert _writes(table, story, sheet) == after_four
    assert dice.drawn == ["1d10"]


def test_a_pick_the_level_does_not_open_is_refused(
    table: Table, srd_content: Seeder
) -> None:
    """Fighter 2 opens no feat: an Ability Score Improvement key is refused,
    nothing granted; the hero's ``choose`` is refused too (the sheet asks)."""
    story, _ = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())
    _with_xp(table, sheet, 6500)
    before = _writes(table, story, sheet)
    key = (
        "feat_legality:take:classes.fighter.ability_score_improvement:"
        f"ability_score_improvement:{ASI}"
    )
    with pytest.raises(InvalidStateError):
        _gain(table, story, _level(sheet, picks=(key,)))
    assert _writes(table, story, sheet) == before
    with (
        pytest.raises(InvalidStateError, match="made on the sheet"),
        table.factory() as s,
    ):
        rpg_sheet.advance(
            s,
            story,
            FIGHTER,
            "fixed",
            expected_revision=0,
            confirm=False,
            dice=None,  # type: ignore[arg-type]
            now=NOW,
            choose=(key,),
        )


def test_an_unresolved_roll_still_holds_a_companions_level(
    table: Table, srd_content: Seeder
) -> None:
    """The level is made under its Turn's own lease (``rpg_sheet.advance``
    does not count it for a companion), but an unresolved roll of the story
    still refuses it, writing nothing, until it is finished."""
    story, _ = _story(table, srd_content)
    sheet = _bind(table, story, _proposal())
    _with_xp(table, sheet, 300)
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    before = _writes(table, story, sheet)
    with pytest.raises(AffectedEventsPendingError):
        _gain(table, story, _level(sheet))
    assert _writes(table, story, sheet) == before
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    _gain(table, story, _level(sheet))
    assert len(_read(table, sheet)[1].level_history or ()) == 2


def test_a_ranger_companion_takes_deft_explorers_expertise_with_level_2(
    table: Table, srd_content: Seeder
) -> None:
    """Ranger 2's Deft Explorer Expertise and two languages are typed
    choices (C31 ``LanguageGrantFact``), the GameMaster's: without them the
    level is refused listing their keys; a language the companion already
    knows is never offered and is refused; with them each is recorded,
    sourced to Deft Explorer, and read back."""
    story, _ = _story(table, srd_content)
    index = real_index()
    state = legal_character(index, RANGER, 1, hit_die=DieSize.D10).model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(current=11, maximum=11, temporary=0),
            "spell_access": (),
        }
    )
    bind_picks = tuple(
        o.key
        for c in mastery_legality.choices(index, state)
        for o in c.options[: c.remaining]
    ) + tuple(
        o.key
        for c in fighting_style.choices(index, state)
        for o in c.options[: c.remaining]
    )
    sheet = _bind(
        table, story, _proposal(sheet=state.model_dump(mode="json"), picks=bind_picks)
    )
    _with_xp(table, sheet, 300)
    _, one = _read(table, sheet)
    style = "feats.archery"
    two = advancement.gained_state(
        index,
        one,
        RANGER,
        rpg_sheet.FIXED_GAIN,
        picks=advancement.LevelPicks(fighting_style=style),
    )
    expertise, languages = sorted(
        proficiency_legality.open_choices(index, two), key=lambda c: c.kind
    )
    assert (expertise.kind, languages.kind) == ("expertise", "language")
    assert expertise.source.record_key == "classes.ranger.deft_explorer"
    assert languages.source.component_key == "languages"
    assert languages.remaining == 2
    known = {g.language for g in one.languages or ()}
    offered = {o.grant.language for o in languages.options}  # type: ignore[union-attr]
    assert known and not known & offered
    pick = proficiency_legality.grant_key(expertise.options[0].grant)
    tongues = tuple(
        proficiency_legality.grant_key(o.grant) for o in languages.options[:2]
    )
    before = _writes(table, story, sheet)
    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _level(sheet, RANGER, fighting_style=style), now=NOW
        )
    assert any(pick in p for p in problems)
    assert any(tongues[0] in p for p in problems)
    with pytest.raises(InvalidStateError):
        _gain(table, story, _level(sheet, RANGER, fighting_style=style))
    with pytest.raises(InvalidStateError):  # the languages left unmade
        _gain(table, story, _level(sheet, RANGER, fighting_style=style, picks=(pick,)))
    stale = tongues[0].replace(
        f'"{languages.options[0].grant.language.value}"',  # type: ignore[union-attr]
        f'"{next(iter(known)).value}"',
    )
    with pytest.raises(InvalidStateError):  # a language it already knows
        _gain(
            table,
            story,
            _level(
                sheet, RANGER, fighting_style=style, picks=(pick, stale, tongues[1])
            ),
        )
    assert _writes(table, story, sheet) == before
    gained = _gain(
        table,
        story,
        _level(sheet, RANGER, fighting_style=style, picks=(pick, *tongues)),
    )
    assert not any("not recorded" in g for g in gained.grants)
    assert (
        sum("language from classes.ranger.deft_explorer" in g for g in gained.grants)
        == 2
    )
    _, after = _read(table, sheet)
    assert expertise.options[0].grant in (after.skill_proficiencies or ())
    for o in languages.options[:2]:
        assert o.grant in (after.languages or ())
    assert proficiency_legality.open_choices(index, after) == ()
    assert proficiency_legality.grant_failures(index, after) == ()
    assert validation.validate_character(index, after) == ()


@pytest.mark.parametrize(
    ("cls", "die", "hit_points", "at_3"),
    [
        (RANGER, DieSize.D10, 11, {"subclass": "classes.ranger.hunter"}),
        (
            "classes.barbarian",
            DieSize.D12,
            13,
            {
                "subclass": "classes.barbarian.path_of_the_berserker",
                "primal_knowledge": primal_key(Skill.SURVIVAL, PRIMAL),
            },
        ),
    ],
)
def test_a_companion_reaches_level_5_by_picking_only_what_refusals_offer(
    table: Table,
    srd_content: Seeder,
    cls: str,
    die: DieSize,
    hit_points: int,
    at_3: dict[str, str],
) -> None:
    """The GameMaster's loop through the production route: propose, read the
    refusal's open choices, pick the first key each offers (an increase only
    appears once its feat is taken), propose again. Ranger 2 (Fighting Style,
    Deft Explorer), Ranger 4 and Barbarian 4 (the ASI and its increase;
    Barbarian's further mastery kind) all close this way; level 5 is legal."""
    story, sheet = _companion_at_1(table, srd_content, cls, die, hit_points)
    index = real_index()
    for level in range(2, 6):
        fields = at_3 if level == 3 else {}
        picks = _offered_picks(table, story, sheet, cls, fields)
        _gain(table, story, _level(sheet, cls, picks=picks, **fields))
    with table.factory() as s:
        five = character_service.read_character(s, sheet).state
        assert load_turn_character(s, sheet, now=NOW).ready
    assert len(five.level_history or ()) == 5
    assert five.hit_points is not None
    assert sheet_legality.stated_maximum(index, five)[0] == five.hit_points.maximum
    assert validation.validate_character(index, five) == ()
    assert not feat_legality.choices(index, five)
    assert not mastery_legality.choices(index, five)
    assert proficiency_legality.open_choices(index, five) == ()


def _companion_at_1(
    table: Table, srd_content: Seeder, cls: str, die: DieSize, hit_points: int
) -> tuple[UUID, UUID]:
    """A bound level 1 companion of *cls* with 6,500 XP banked."""
    story, _ = _story(table, srd_content)
    index = real_index()
    state = legal_character(index, cls, 1, hit_die=die).model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(
                current=hit_points, maximum=hit_points, temporary=0
            ),
            "spell_access": (),
        }
    )
    bind_picks = tuple(
        o.key
        for c in mastery_legality.choices(index, state)
        for o in c.options[: c.remaining]
    ) + tuple(
        o.key
        for c in fighting_style.choices(index, state)
        for o in c.options[: c.remaining]
    )
    # Only One Base AC, the GameMaster's at bind: the Barbarian's Unarmored
    # Defense (its higher AC unarmored), never the listed-first default.
    bind_picks += tuple(
        f"{companions.BASE_AC_PREFIX}{c}"
        for c in armor_class_legality.setup_choices(index, state)
        if c != "default"
    )
    sheet = _bind(
        table, story, _proposal(sheet=state.model_dump(mode="json"), picks=bind_picks)
    )
    _with_xp(table, sheet, 6500)
    return story, sheet


def _offered_picks(
    table: Table, story: UUID, sheet: UUID, cls: str, fields: dict[str, str]
) -> tuple[str, ...]:
    """The GameMaster's loop: propose, pick the first key each refusal's open
    choice offers, propose again, until the level is not refused."""
    picks: tuple[str, ...] = ()
    for _ in range(4):
        with table.factory() as s:
            problems = companions.advance_problems(
                s, story, _level(sheet, cls, picks=picks, **fields), now=NOW
            )
        if not problems:
            return picks
        offered = tuple(
            p.split(" from: ", 1)[1].split(" (", 1)[0]
            for p in problems
            if " from: " in p and "only with" not in p
        )
        assert offered, problems
        picks += offered
    raise AssertionError(problems)


HUNTER = "classes.ranger.hunter"
PREY = "feature_option:classes.ranger.hunter.hunters_prey:hunters_prey:"


def test_a_hunter_companion_takes_the_hunters_prey_option_its_refusal_offers(
    table: Table, srd_content: Seeder
) -> None:
    """Gear pass 10 (C28): Ranger 3 (Hunter) offered Hunter's Prey's options
    in its refusal and then refused the offered key, since the level's picks
    never reached the feature-option module a bind uses. The offered key is
    now taken; one not offered, or a second option for the feature, is still
    refused, writing nothing and rolling no die."""
    story, sheet = _companion_at_1(table, srd_content, RANGER, DieSize.D10, 11)
    _gain(
        table,
        story,
        _level(sheet, RANGER, picks=_offered_picks(table, story, sheet, RANGER, {})),
    )
    index = real_index()
    _, two = _read(table, sheet)
    (offer,) = companions.level_offers(index, two)
    hunter = offer["subclass"][HUNTER]["picks"]
    (prey,) = [c for c in hunter if c["kind"] == "feature option"]
    assert prey["options"] and all(k.startswith(PREY) for k in prey["options"])
    assert f"{PREY}colossus_slayer" in prey["options"]

    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _level(sheet, RANGER, subclass=HUNTER), now=NOW
        )
    assert any(f"{PREY}colossus_slayer" in p for p in problems), problems
    rest = tuple(
        k
        for k in _offered_picks(table, story, sheet, RANGER, {"subclass": HUNTER})
        if not k.startswith(PREY)
    )
    before = _writes(table, story, sheet)
    dice = _Dice()
    for bad in (
        (f"{PREY}not_an_option",),
        tuple(prey["options"][:2]),
        ("feature_option:classes.ranger.hunter.hunters_prey:other:colossus_slayer",),
    ):
        with pytest.raises(InvalidStateError):
            _gain(
                table,
                story,
                _level(
                    sheet,
                    RANGER,
                    hit_points="rolled",
                    subclass=HUNTER,
                    picks=(*rest, *bad),
                ),
                dice=dice,
            )
        assert _writes(table, story, sheet) == before
    assert dice.drawn == []

    gained = _gain(
        table,
        story,
        _level(sheet, RANGER, subclass=HUNTER, picks=(*rest, f"{PREY}colossus_slayer")),
    )
    assert any("Colossus Slayer chosen" in g for g in gained.grants)
    _, three = _read(table, sheet)
    (record,) = [
        c
        for c in three.choices or ()
        if c.source.record_key == "classes.ranger.hunter.hunters_prey"
    ]
    assert [o.option_key for o in record.selected] == ["colossus_slayer"]
    assert validation.validate_character(index, three) == ()
    # Recorded: nothing is offered again, and a stale repeat is refused.
    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _level(sheet, RANGER, picks=(f"{PREY}colossus_slayer",)), now=NOW
        )
    assert problems and not any(
        "open choice at" in p and PREY in p.split(" from: ", 1)[-1] for p in problems
    ), problems
