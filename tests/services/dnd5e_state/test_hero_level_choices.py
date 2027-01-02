"""#231 M2: the hero makes, with a level, what that level newly opens and
the sheet's revision gate (AC2) requires made: Barbarian and Fighter 4's
further Weapon Mastery kind, Ranger 2's Deft Explorer Expertise.

Before this, a legal Fighter 3 with its three kinds was refused level 4
("choose 4 kinds of weapon for Weapon Mastery (3 chosen)"): the gate
counts the open kind as a new failure, and the kind was only offered on the
sheet after a gain that could never be made. The gate is unchanged: the
offer now lists the choice (``gain_choices``), its key is sent in
``choose``, and a gain without it is still refused. Each refusal writes
nothing and rolls no die. An Ability Score Improvement stays the sheet's
(it blocks the next level until made, and a Constitution increase reaches
the maximum before level 5 is judged).
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import Currency, Dnd5eCharacterState, RecordChoice
from afterworlds.models.enums import DiceHandling
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.rpg import (
    advancement,
    feat_legality,
    mastery_legality,
    proficiency_legality,
    sheet_legality,
)
from afterworlds.pipeline.rpg.spatial_turn import JUMPER
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import (
    InvalidStateError,
    StaleRevisionError,
)
from tests.pipeline.rpg.c28_species import family, without_at
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import (
    FIXED,
    HIT_DIE,
    LEVEL_1,
    Dice,
    Seeder,
    held,
    set_dice,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review

FIGHTER = "classes.fighter"
BARBARIAN = "classes.barbarian"
RANGER = "classes.ranger"
XP = {2: 300, 3: 900, 4: 2700, 5: 6500}


def _hero(class_key: str, level: int, xp: int, **kw: object) -> Dnd5eCharacterState:
    """A legal single-class hero at *level* (every choice made), fixed gains,
    the stated maximum stored, with *xp*."""
    index = real_index()
    state = legal_character(index, class_key, level, hit_die=HIT_DIE[class_key], **kw)
    state = state.model_copy(
        update={
            "hit_point_gains": (LEVEL_1, *(FIXED,) * (level - 1)),
            "experience_points": xp,
            # The builders' base scores cost 22 of Point Cost's 27: judged at
            # bind, at every gain and after a level 4 increase.
            "ability_score_method": "point_cost",
        }
    )
    top, why = sheet_legality.stated_maximum(index, state)
    assert top is not None, why
    assert state.hit_points is not None
    return state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(
                update={"maximum": top, "current": top}
            )
        }
    )


def _advance(
    table: Table,
    story: UUID,
    class_key: str,
    method: str = "fixed",
    *,
    revision: int = 1,
    confirm: bool = True,
    choose: tuple[str, ...] = (),
    dice: Dice | None = None,
    roll: int | None = None,
) -> rpg_sheet.LevelGain:
    with table.factory() as s, s.begin():
        return rpg_sheet.advance(
            s,
            story,
            class_key,
            method,  # type: ignore[arg-type]
            expected_revision=revision,
            confirm=confirm,
            dice=dice or Dice(1),
            now=NOW,
            roll=roll,
            choose=choose,
        )


def _refused(table: Table, story: UUID, *args: object, **kw: object) -> str:
    with pytest.raises(InvalidStateError) as caught:
        _advance(table, story, *args, **kw)  # type: ignore[arg-type]
    return " ".join(f.detail for f in caught.value.failures)


def _events(table: Table, story: UUID) -> list[tuple[str, dict]]:  # type: ignore[type-arg]
    with table.factory() as s:
        rows = s.scalars(
            sa.select(RpgSheetAdvancementORM)
            .where(RpgSheetAdvancementORM.story_id == str(story))
            .order_by(RpgSheetAdvancementORM.sequence)
        ).all()
        return [(r.kind, dict(r.payload)) for r in rows]


def _offer(table: Table, story: UUID, class_key: str) -> rpg_sheet.LevelOffer:
    found = review(table, story)
    assert found.problems == () and found.advancement_blockers == ()
    (offer,) = (o for o in held(found.offers) if o.class_record_key == class_key)
    assert offer.refusal is None
    return offer


def _kinds(state: Dnd5eCharacterState) -> list[str]:
    return [
        s.record_key
        for c in state.choices or ()
        if c.choice_id.endswith("weapon_mastery")
        for s in c.selected
        if isinstance(s, RecordChoice)
    ]


@pytest.mark.parametrize(
    ("class_key", "subclass", "kinds"),
    [
        (FIGHTER, "classes.fighter.champion", 4),
        (BARBARIAN, "classes.barbarian.path_of_the_berserker", 3),
    ],
)
def test_a_legal_level_3_gains_4_with_its_further_mastery_kind(
    table: Table, srd_content: Seeder, class_key: str, subclass: str, kinds: int
) -> None:
    index = real_index()
    start = _hero(class_key, 3, XP[4], subclass=subclass)
    assert validation.validate_character(index, start) == ()
    assert mastery_legality.choices(index, start) == ()
    story, sheet = in_story(table, srd_content, start)
    offer = _offer(table, story, class_key)
    (choice,) = offer.gain_choices
    assert choice.remaining == 1 and choice.kind == "weapon mastery kind"
    offered = [o.key for o in choice.options]
    held_kinds = _kinds(start)
    assert len(held_kinds) == kinds - 1
    # Never a kind already chosen.
    assert not [k for k in offered if k.rsplit(":", 1)[-1] in held_kinds]
    pick = offered[0]

    # AC2 is not weakened: without the kind the gate refuses, writing nothing.
    assert f"choose {kinds} kinds of weapon" in _refused(table, story, class_key)
    # A kind not offered (one already held), the same kind twice, and a feat
    # key (the sheet's) are refused before any die.
    held_key = pick.rsplit(":", 1)[0] + ":" + held_kinds[0]
    assert "only what this level offers" in _refused(
        table, story, class_key, choose=(held_key,)
    )
    assert "each once" in _refused(table, story, class_key, choose=(pick, pick))
    assert "made on the sheet" in _refused(
        table, story, class_key, choose=("feat_legality:take:x",)
    )
    rolled = Dice(6)
    assert "only what this level offers" in _refused(
        table, story, class_key, "rolled", choose=(held_key,), dice=rolled
    )
    assert rolled.asked == []
    assert reloaded(table, sheet)[0] == 1 and _events(table, story) == []

    gain = _advance(table, story, class_key, choose=(pick,))
    assert gain.class_level == 4 and gain.choose == (pick,)
    assert any("Weapon Mastery" in g for g in gain.grants)
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert _kinds(after) == [*held_kinds, pick.rsplit(":", 1)[-1]]
    assert validation.validate_character(index, after) == ()
    assert mastery_legality.choices(index, after) == ()
    assert after.hit_points is not None and start.hit_points is not None
    assert after.hit_points.maximum == sheet_legality.stated_maximum(index, after)[0]
    assert after.hit_points.current == start.hit_points.current
    ((kind, payload),) = _events(table, story)
    assert kind == "advanced" and payload["choose"] == [pick]
    assert "gamemaster_picks" not in payload and "decided" not in payload
    # The level 4 Ability Score Improvement is the sheet's: it now blocks 5.
    (blocker,) = rpg_sheet.advancement_blockers(
        index, after.model_copy(update={"experience_points": XP[5]})
    )
    assert "ability_score_improvement" in blocker
    # The same confirmed request again is stale: nothing gained twice.
    with pytest.raises(StaleRevisionError):
        _advance(table, story, class_key, choose=(pick,))


@pytest.mark.parametrize(
    ("class_key", "level", "subclass"),
    [
        (FIGHTER, 2, None),
        ("classes.monk", 3, "classes.monk.warrior_of_the_open_hand"),
        ("classes.paladin", 3, "classes.paladin.oath_of_devotion"),
        ("classes.rogue", 3, "classes.rogue.thief"),
        (RANGER, 2, None),
        (BARBARIAN, 2, None),
    ],
)
def test_a_level_opening_no_gate_choice_offers_none(
    class_key: str, level: int, subclass: str | None
) -> None:
    """Inapplicable pairs: Fighter 3 grows no mastery count; Monk, Paladin and
    Rogue 4 open only the Ability Score Improvement (the sheet's); Ranger 3
    opens nothing the gate counts; Barbarian 3's Primal Knowledge is the
    level's own pick (``primal_knowledge``), never asked twice."""
    index = real_index()
    state = _hero(class_key, level, XP[level + 1], subclass=subclass)
    if subclass is not None:
        assert state.classes is not None
        assert state.classes[0].subclass_record_key == subclass
    assert advancement.gain_refusal(index, state, class_key) is None
    assert rpg_sheet._gain_choices(index, state, class_key) == ()


def _expertise_and_languages(
    offer: rpg_sheet.LevelOffer,
) -> tuple[mastery_legality.Choice, mastery_legality.Choice]:
    """Ranger 2's two gain choices, by kind: Expertise, then languages."""
    by_kind = {c.kind: c for c in offer.gain_choices}
    assert sorted(by_kind) == ["expertise", "language"]
    return by_kind["expertise"], by_kind["language"]


def test_a_ranger_takes_deft_explorers_expertise_with_level_2(
    table: Table, srd_content: Seeder
) -> None:
    """Deft Explorer's Expertise and its two languages (C31
    ``LanguageGrantFact``) are the player's, made with the level: each left
    unmade refuses it, a known language is not offered, and the picks are
    recorded sourced to Deft Explorer and read back."""
    index = real_index()
    start = _hero(RANGER, 1, XP[2])
    story, sheet = in_story(table, srd_content, start)
    offer = _offer(table, story, RANGER)
    choice, languages = _expertise_and_languages(offer)
    assert "deft_explorer" in choice.source and choice.remaining == 1
    assert languages.source == "classes.ranger.deft_explorer/languages"
    assert (languages.kind, languages.remaining) == ("language", 2)
    known = [proficiency_legality.grant_key(g) for g in start.languages or ()]
    assert known and all(k.startswith("languages:") for k in known)
    offered = [o.key for o in languages.options]
    assert all(k.startswith("languages:") for k in offered)
    assert not {k.split('"language":')[1].split(",")[0] for k in known} & {
        k.split('"language":')[1].split(",")[0] for k in offered
    }
    pick = choice.options[0].key
    tongues = tuple(offered[:2])
    assert pick.startswith("skill_proficiencies:")
    assert "Expertise" in _refused(table, story, RANGER, choose=tongues)
    assert "language" in _refused(table, story, RANGER, choose=(pick,))
    assert "only what this level offers" in _refused(
        table, story, RANGER, choose=(pick, known[0], tongues[0])
    )
    assert reloaded(table, sheet)[0] == 1 and _events(table, story) == []
    gain = _advance(table, story, RANGER, choose=(pick, *tongues))
    assert any("Expertise" in g for g in gain.grants)
    assert (
        sum("language from classes.ranger.deft_explorer" in g for g in gain.grants) == 2
    )
    _, after = reloaded(table, sheet)
    assert [
        proficiency_legality.grant_key(g)
        for g in after.skill_proficiencies or ()
        if g.expertise and g.source.record_key == "classes.ranger.deft_explorer"
    ] == [pick]
    assert [
        proficiency_legality.grant_key(g)
        for g in after.languages or ()
        if g.source.record_key == "classes.ranger.deft_explorer"
    ] == list(tongues)
    assert validation.validate_character(index, after) == ()
    assert proficiency_legality.open_choices(index, after) == ()
    assert proficiency_legality.grant_failures(index, after) == ()
    with pytest.raises(StaleRevisionError):
        _advance(table, story, RANGER, choose=(pick, *tongues))


def test_a_player_rolled_ranger_2_keeps_its_languages_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """Stored with the die request before any result, the languages gain
    the level with the result alone; other languages are refused while the
    request is open, and nothing is recorded until the result."""
    start = _hero(RANGER, 1, XP[2])
    story, sheet = in_story(table, srd_content, start)
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    choice, languages = _expertise_and_languages(_offer(table, story, RANGER))
    picks = (choice.options[0].key, *(o.key for o in languages.options[:2]))
    other = (choice.options[0].key, *(o.key for o in languages.options[2:4]))
    assert _advance(table, story, RANGER, "rolled", choose=picks).roll is None
    request = review(table, story).die_request
    assert request is not None and request.choose == picks
    assert reloaded(table, sheet)[0] == 1
    assert "made with the roll request" in _refused(
        table, story, RANGER, "rolled", choose=other, roll=7
    )
    gain = _advance(table, story, RANGER, "rolled", roll=7)
    assert gain.choose == picks
    _, after = reloaded(table, sheet)
    assert {proficiency_legality.grant_key(g) for g in after.languages or ()} >= set(
        picks[1:]
    )
    assert [k for k, _ in _events(table, story)] == ["pending", "advanced"]


def test_a_player_rolled_level_keeps_its_choice_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """Under ``player_rolls`` the kind is stored with the die request before
    any result; the result alone (the UI sends no picks with it) gains the
    level with that kind; another kind is refused while the request is
    open; the same result again is stale."""
    start = _hero(FIGHTER, 3, XP[4], subclass="classes.fighter.champion")
    story, sheet = in_story(table, srd_content, start)
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    (choice,) = _offer(table, story, FIGHTER).gain_choices
    pick, other = choice.options[0].key, choice.options[1].key
    assert _advance(table, story, FIGHTER, "rolled", choose=(pick,)).roll is None
    request = review(table, story).die_request
    assert request is not None and request.choose == (pick,)
    assert reloaded(table, sheet)[0] == 1
    assert "made with the roll request" in _refused(
        table, story, FIGHTER, "rolled", choose=(other,), roll=7
    )
    gain = _advance(table, story, FIGHTER, "rolled", roll=7)
    assert gain.roll == 7 and gain.choose == (pick,)
    _, after = reloaded(table, sheet)
    assert pick.rsplit(":", 1)[-1] in _kinds(after)
    assert start.hit_points is not None and after.hit_points is not None
    con = (start.ability_scores.constitution - 10) // 2  # type: ignore[union-attr]
    assert after.hit_points.maximum == start.hit_points.maximum + max(1, 7 + con)
    assert [k for k, _ in _events(table, story)] == ["pending", "advanced"]
    with pytest.raises((StaleRevisionError, InvalidStateError)):
        _advance(table, story, FIGHTER, "rolled", roll=7, revision=1)


def test_a_server_rolled_level_rolls_once_after_its_choice_is_judged(
    table: Table, srd_content: Seeder
) -> None:
    start = _hero(FIGHTER, 3, XP[4], subclass="classes.fighter.champion")
    story, sheet = in_story(table, srd_content, start)
    (choice,) = _offer(table, story, FIGHTER).gain_choices
    dice = Dice(5)
    _refused(table, story, FIGHTER, "rolled", dice=dice)
    assert dice.asked == [] and reloaded(table, sheet)[0] == 1
    gain = _advance(
        table, story, FIGHTER, "rolled", choose=(choice.options[0].key,), dice=dice
    )
    assert dice.asked == ["1d10"] and gain.roll == 5


def test_level_4s_ability_score_improvement_is_made_on_the_sheet_then_5_is_gained(
    table: Table, srd_content: Seeder
) -> None:
    """The sibling the gate does not count: Fighter 4 is gained with its
    kind, the Ability Score Improvement is then taken on the sheet with a
    Constitution increase (the maximum follows it at every level), and
    level 5 offers no gate choice and is gained."""
    index = real_index()
    start = _hero(FIGHTER, 3, XP[5], subclass="classes.fighter.champion")
    story, sheet = in_story(table, srd_content, start)
    (choice,) = _offer(table, story, FIGHTER).gain_choices
    _advance(table, story, FIGHTER, choose=(choice.options[0].key,))
    # Take the feat, then its Constitution increase, by the keys offered.
    take = next(
        o.key
        for c in feat_legality.choices(index, reloaded(table, sheet)[1])
        for o in c.options
        if "ability_score_improvement" in o.key
    )
    with table.factory() as s, s.begin():
        rpg_sheet.repair(
            s, story, None, expected_revision=2, confirm=True, now=NOW, choose=(take,)
        )
    revision, mid = reloaded(table, sheet)
    increase = next(
        o.key
        for c in feat_legality.choices(index, mid)
        for o in c.options
        if AbilityScore.CONSTITUTION.value in o.key.lower()
    )
    with table.factory() as s, s.begin():
        rpg_sheet.repair(
            s,
            story,
            None,
            expected_revision=revision,
            confirm=True,
            now=NOW,
            choose=(increase,),
        )
    revision, four = reloaded(table, sheet)
    assert feat_legality.choices(index, four) == ()
    assert four.hit_points is not None and mid.hit_points is not None
    assert four.hit_points.maximum == sheet_legality.stated_maximum(index, four)[0]
    # Constitution 13 to at least 14: +1 Hit Point at each of the 4 levels.
    assert four.hit_points.maximum == mid.hit_points.maximum + 4
    offer = _offer(table, story, FIGHTER)
    assert offer.gain_choices == ()
    _advance(table, story, FIGHTER, revision=revision)
    _, five = reloaded(table, sheet)
    assert five.hit_points is not None
    assert five.hit_points.maximum == sheet_legality.stated_maximum(index, five)[0]
    assert validation.validate_character(index, five) == ()
    assert [c.level for c in five.classes or ()] == [5]
    assert DieSize.D10 in {p.die for p in five.hit_point_dice or ()}


def _take_asi(table: Table, story: UUID, sheet: UUID) -> None:
    """The open Ability Score Improvement made on the sheet: its take key,
    then a Constitution increase, each by the keys offered."""
    index = real_index()
    for want in ("ability_score_improvement", AbilityScore.CONSTITUTION.value):
        revision, state = reloaded(table, sheet)
        key = next(
            o.key
            for c in feat_legality.choices(index, state)
            for o in c.options
            if want in o.key.lower()
        )
        with table.factory() as s, s.begin():
            rpg_sheet.repair(
                s,
                story,
                None,
                expected_revision=revision,
                confirm=True,
                now=NOW,
                choose=(key,),
            )
    assert feat_legality.choices(index, reloaded(table, sheet)[1]) == ()


ROGUE = "classes.rogue"
THIEF = "classes.rogue.thief"


def with_c28_jumper(monkeypatch: pytest.MonkeyPatch) -> None:
    """The live route's binding, required to record C28's typed Jumper (the
    candidate's own payload, ``review-15d-m2/native-c28``): nothing is added.
    Every module that binds ``authority_index`` at import reads the same
    index; ``companions`` imports it per call."""
    from afterworlds.services.dnd5e_state import adoption, authority, holdings, turn
    from afterworlds.services.dnd5e_state import service as character_service
    from tests.pipeline.rpg.c28_martial import martial_index

    real = authority.authority_index

    def typed(*args: object, **kwargs: object) -> object:
        index = real(*args, **kwargs)  # type: ignore[arg-type]
        # Seeding reads the index before the Thief's records are loaded; then
        # the bound release must record Jumper itself (nothing is added).
        if JUMPER[0] not in index.records:
            return index
        return martial_index(index, JUMPER)

    for module in (authority, rpg_sheet, character_service, turn, holdings, adoption):
        monkeypatch.setattr(module, "authority_index", typed)


def without_c28_jumper(monkeypatch: pytest.MonkeyPatch) -> None:
    """The live route's binding with Jumper's typing removed in memory: a
    binding that records it as prose (as C27 did), the negative control."""
    from afterworlds.services.dnd5e_state import adoption, authority, holdings, turn
    from afterworlds.services.dnd5e_state import service as character_service

    real = authority.authority_index

    def prose(*args: object, **kwargs: object) -> object:
        index = real(*args, **kwargs)  # type: ignore[arg-type]
        if JUMPER[0] not in index.records:
            return index
        return without_at(
            index, (JUMPER,), lambda f: family(f) == "ability_substitution"
        )

    for module in (authority, rpg_sheet, character_service, turn, holdings, adoption):
        monkeypatch.setattr(module, "authority_index", prose)


@pytest.mark.parametrize(
    ("class_key", "typed"),
    [
        (BARBARIAN, False),
        (FIGHTER, False),
        ("classes.monk", False),
        ("classes.paladin", False),
        (RANGER, False),
        # The selected release types Thief's Jumper: 1 to 5, no skip (True).
        # Negative, Jumper's typing removed (prose, as C27): Rogue 3 is
        # refused by name, writing nothing (False).
        (ROGUE, False),
        (ROGUE, True),
    ],
)
def test_each_martial_class_advances_to_5_through_the_sheet(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    class_key: str,
    typed: bool,
) -> None:
    """The ordinary route, level by level from 1: every choice an offer makes
    is answered with its first option (subclass, Primal Knowledge, each
    ``gain_choices`` entry), the level 4 Ability Score Improvement is taken
    on the sheet, and each gained sheet validates with its stated maximum."""
    if typed:
        with_c28_jumper(monkeypatch)
    elif class_key == ROGUE:
        without_c28_jumper(monkeypatch)
    index = real_index()
    state = _hero(class_key, 1, XP[5])
    story, sheet = in_story(table, srd_content, state)
    for level in range(2, 6):
        found = review(table, story)
        if found.advancement_blockers:
            (blocker,) = found.advancement_blockers
            assert "ability_score_improvement" in blocker and level == 5
            _take_asi(table, story, sheet)
            found = review(table, story)
        (offer,) = (o for o in held(found.offers) if o.class_record_key == class_key)
        if (class_key, level) == (ROGUE, 3) and not typed:
            assert offer.refusal is not None and "Jumper" in offer.refusal
            before = reloaded(table, sheet)
            with pytest.raises(InvalidStateError, match="Jumper"):
                _advance(table, story, ROGUE, revision=before[0])
            assert reloaded(table, sheet) == before
            return
        assert offer.refusal is None, offer.refusal
        if (class_key, level) == (ROGUE, 3):
            assert offer.subclass_options == (THIEF,)
        choose = tuple(
            o.key for c in offer.gain_choices for o in c.options[: c.remaining]
        )
        picks = advancement.LevelPicks(
            subclass=offer.subclass_options[0] if offer.subclass_options else None,
            primal_knowledge=(
                proficiency_legality.grant_key(offer.primal_knowledge_options[0])
                if offer.primal_knowledge_options
                else None
            ),
        )
        revision = reloaded(table, sheet)[0]
        with table.factory() as s, s.begin():
            rpg_sheet.advance(
                s,
                story,
                class_key,
                "fixed",
                expected_revision=revision,
                confirm=True,
                dice=Dice(1),
                now=NOW,
                picks=picks,
                choose=choose,
            )
        _, after = reloaded(table, sheet)
        assert sum(c.level for c in after.classes or ()) == level
        assert validation.validate_character(index, after) == (), level
        assert after.hit_points is not None
        assert (
            after.hit_points.maximum == sheet_legality.stated_maximum(index, after)[0]
        )
        assert mastery_legality.choices(index, after) == ()
    _, five = reloaded(table, sheet)
    assert len(five.level_history or ()) == 5
    if class_key == ROGUE:
        assert five.classes is not None
        assert five.classes[0].subclass_record_key == THIEF


@pytest.mark.parametrize("typed", [False, True])
def test_a_gamemaster_rogue_companion_follows_the_same_gate(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch, typed: bool
) -> None:
    """OD-M2-1: a classed companion advances by the GameMaster's picks on its
    own sheet, by the hero's validation. Jumper typed (the selected release):
    Thief at 3, the Ability Score Improvement and its increase at 4, level 5;
    reloaded, ready and valid. Untyped (prose, as C27): Rogue 3 refused
    naming Jumper, writing nothing and rolling no die."""
    from afterworlds.pipeline.rpg import fighting_style
    from afterworlds.services import companions
    from afterworlds.services.dnd5e_state import service as character_service
    from afterworlds.services.dnd5e_state.turn import load_turn_character
    from tests.services.dnd5e_state.test_companion_bind import (
        _bind,
        _proposal,
        _story,
    )
    from tests.services.dnd5e_state.test_companion_level_choices import (
        _Dice,
        _gain,
        _level,
        _with_xp,
        _writes,
    )

    if typed:
        with_c28_jumper(monkeypatch)
    else:
        without_c28_jumper(monkeypatch)
    index = real_index()
    story, _ = _story(table, srd_content)
    # C28 binds a companion with its starting equipment: both packages' gold
    # (Rogue B 100 GP, Sage B 50 GP), so it holds nothing else.
    state = _hero(ROGUE, 1, 0).model_copy(
        update={"spell_access": (), "currency": {Currency.GP: 150}}
    )
    gold = {"options": {ROGUE: "B", "character_origins.sage": "B"}}
    bind_picks = tuple(
        o.key
        for c in (
            *mastery_legality.choices(index, state),
            *fighting_style.choices(index, state),
        )
        for o in c.options[: c.remaining]
    )
    sheet = _bind(
        table,
        story,
        _proposal(
            sheet=state.model_dump(mode="json"),
            picks=bind_picks,
            starting_equipment=gold,
            holdings=(),
        ),
    )
    _with_xp(table, sheet, XP[5])
    for level in range(2, 6):
        fields = {"subclass": THIEF} if level == 3 else {}
        if level == 3 and not typed:
            before = _writes(table, story, sheet)
            dice = _Dice()
            with pytest.raises(InvalidStateError, match="Jumper"):
                _gain(table, story, _level(sheet, ROGUE, **fields), dice=dice)
            assert _writes(table, story, sheet) == before and dice.drawn == []
            return
        # The GameMaster's loop: read the refusal's open keys, propose again.
        picks: tuple[str, ...] = ()
        for _ in range(4):
            with table.factory() as s:
                problems = companions.advance_problems(
                    s, story, _level(sheet, ROGUE, picks=picks, **fields), now=NOW
                )
            if not problems:
                break
            offered = tuple(
                p.split(" from: ", 1)[1].split(" (", 1)[0]
                for p in problems
                if " from: " in p and "only with" not in p
            )
            assert offered, problems
            picks += offered
        assert not problems, problems
        _gain(table, story, _level(sheet, ROGUE, picks=picks, **fields))
    with table.factory() as s:
        five = character_service.read_character(s, sheet).state
        assert load_turn_character(s, sheet, now=NOW).ready
    assert len(five.level_history or ()) == 5
    assert five.classes is not None and five.classes[0].subclass_record_key == THIEF
    assert five.hit_points is not None
    assert sheet_legality.stated_maximum(index, five)[0] == five.hit_points.maximum
    assert validation.validate_character(index, five) == ()
    assert feat_legality.choices(index, five) == ()


def test_fighter_4_is_gained_with_its_kind_over_http(
    table: Table,
    srd_content: Seeder,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real route: the view's offer carries ``gain_choices``; a confirm
    without the kind is a ``422`` that changes nothing; with it (``choose``)
    the level is gained; the retried confirmation is a ``409``."""
    from fastapi.testclient import TestClient

    from afterworlds.api.app import create_app
    from afterworlds.api.config import ApiSettings
    from afterworlds.api.rpg_sheet import RpgSheet

    start = _hero(FIGHTER, 3, XP[4], subclass="classes.fighter.champion")
    story, sheet = in_story(table, srd_content, start)
    monkeypatch.setenv(
        "AFTERWORLDS_RETRIEVAL_PERSIST_DIRECTORY", str(tmp_path / "chroma")
    )
    app = create_app(
        ApiSettings(
            database_url=f"sqlite:///{(tmp_path / 'app.db').as_posix()}",
            frontend_dist_dir=tmp_path / "no_dist",
        )
    )
    url = f"/api/stories/{story}/rpg/sheet"
    body = {
        "expected_sheet_revision": 1,
        "class_record_key": FIGHTER,
        "method": "fixed",
        "confirm": True,
    }
    with TestClient(app) as client:
        app.state.rpg_sheet = RpgSheet(table.factory, Dice(6))
        (offer,) = [o for o in client.get(url).json()["offers"] if o["class_level"] > 1]
        (choice,) = offer["gain_choices"]
        assert choice["remaining"] == 1 and choice["options"]
        pick = choice["options"][0]["key"]
        missing = client.post(f"{url}/advance", json=body)
        assert missing.status_code == 422
        assert "choose 4 kinds" in missing.text
        assert reloaded(table, sheet)[0] == 1
        resp = client.post(f"{url}/advance", json={**body, "choose": [pick]})
        assert resp.status_code == 200, resp.json()
        view = resp.json()
        assert (view["level"], view["sheet_revision"]) == (4, 2)
        assert view["level_gain"]["choose"] == [pick]
        retried = client.post(f"{url}/advance", json={**body, "choose": [pick]})
        assert retried.status_code == 409
    assert pick.rsplit(":", 1)[-1] in _kinds(reloaded(table, sheet)[1])
