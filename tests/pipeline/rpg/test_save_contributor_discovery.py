"""CRD Issue 15d (#231 M1, AC1): who can change a save.

1. A subclass contributor is held from the class level its own record types
   (``progression_entry`` on the feature: Survivor at Fighter 18), not from
   the moment the subclass is chosen. A level-3 Devotion Paladin, Fiend
   Warlock or Champion saves; at the gain level the hold refuses again.
2. An external aura (Aura of Protection and kin) is checked, before any
   die, on every save a Turn can bring: forced saves, a dying subject's
   ``begin_turn`` death save, and the zero-HP saves damage can bring
   (Relentless Rage, Undead Fortitude)."""

from __future__ import annotations

import dataclasses
import json
from functools import partial
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    ProgressionEntryFact,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    Encounter,
    InitiativeEntry,
    OriginSelection,
    TurnCoordination,
)
from afterworlds.models.enums import (
    ConditionVisibility,
    DiceHandling,
    RollVisibility,
)
from afterworlds.models.rpg import DiceResult, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import bystanders, lifecycle, mastery, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.defense import condition_immune
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref
from tests.pipeline.rpg.test_rage import _barbarian, _with_state
from tests.pipeline.rpg.test_regeneration import CHARACTER, TROLL, _down
from tests.pipeline.rpg.test_relentless_persistent_rage import berserker
from tests.pipeline.rpg.test_turn_sequencing import actor_turn
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

DEVOTION = "classes.paladin.oath_of_devotion"
FIEND = "classes.warlock.fiend_patron"
CHAMPION = "classes.fighter.champion"
LUCK = f"{FIEND}.dark_ones_own_luck"


def _pc(
    cls: str, level: int, sub: str | None = None, index: AuthorityIndex | None = None
) -> TurnCharacter:
    """A legal *cls* *level*; Human, so no species trait touches its saves
    (the builder's default Elf has Fey Ancestry against Charmed)."""
    index = index or real_index()
    state = legal_character(index, cls, level, subclass=sub).model_copy(
        update={"species": OriginSelection(record_key="character_origins.human")}
    )
    return srd_character(state, index=index)


def _dying(character: TurnCharacter) -> TurnCharacter:
    state = character.stored.state
    assert state.hit_points is not None
    down = ConditionInstance(
        instance_id="down",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
    )
    return srd_character(
        state.model_copy(
            update={
                "hit_points": state.hit_points.model_copy(update={"current": 0}),
                "conditions": (down,),
            }
        ),
        items=character.items,
        index=character.index,
    )


def _refusal(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


# ---------------------------------------------------------------------------
# 1. Subclass contributors are held from their typed gain level
# ---------------------------------------------------------------------------


def test_every_held_subclass_contributor_types_one_gain_level() -> None:
    """The level a hold reads exists for every subclass key the save,
    death-save and aura lists name, so none falls back to "held"."""
    index = real_index()
    keys = (
        saves.SAVE_CONTRIBUTORS.keys()
        | lifecycle.DEATH_SAVE_CONTRIBUTORS
        | bystanders.AURAS
    )
    subclass = sorted(k for k in keys if k.count(".") == 3)
    assert {DEVOTION + ".aura_of_devotion", LUCK, CHAMPION + ".survivor"} <= set(
        subclass
    )
    for key in subclass:
        levels = [e.level for e in index.progression(key) if e.entitlement_key == key]
        assert len(levels) == 1, key


@pytest.mark.parametrize("imposes", [frozenset(), frozenset({ConditionKind.CHARMED})])
def test_a_level_3_devotion_paladin_saves(imposes: frozenset[ConditionKind]) -> None:
    """#231 priority finding: "prove a level-3 Devotion Paladin can save".
    Aura of Devotion (7) and Holy Nimbus (20) are not yet gained."""
    prepared = saves.prepare(
        _pc("classes.paladin", 3, DEVOTION), AbilityScore.WISDOM, 15, "t", imposes
    )
    assert prepared.expression == "1d20"


def test_aura_of_devotion_holds_again_from_level_7() -> None:
    """Held from its gain level 7. Superseded C24 types neither aura: the
    Charmed save refuses, as before C25. Recorded C25 executes both: the
    save rolls with Aura of Protection, and Immunity to Charmed comes at 7,
    not at 6."""
    from tests.pipeline.rpg.test_certification import _superseded_c24_index

    refusal = _refusal(
        lambda: saves.prepare(
            _pc("classes.paladin", 7, DEVOTION, index=_superseded_c24_index()),
            AbilityScore.WISDOM,
            15,
            "t",
            frozenset({ConditionKind.CHARMED}),
        )
    )
    # Aura of Protection (Paladin 6) is found first, in key order.
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "aura_of" in refusal.detail
    seventh = _pc("classes.paladin", 7, DEVOTION)
    prepared = saves.prepare(
        seventh, AbilityScore.WISDOM, 15, "t", frozenset({ConditionKind.CHARMED})
    )
    assert "aura_of_protection" in prepared.breakdown
    assert condition_immune(seventh, ConditionKind.CHARMED)
    assert not condition_immune(
        _pc("classes.paladin", 6, DEVOTION), ConditionKind.CHARMED
    )


@pytest.mark.parametrize(("level", "held"), [(3, False), (5, False), (6, True)])
def test_dark_ones_own_luck_holds_from_warlock_6(level: int, held: bool) -> None:
    fiend = _pc("classes.warlock", level, FIEND)
    if held:
        refusal = _refusal(lambda: saves.prepare(fiend, AbilityScore.WISDOM, 15, "t"))
        assert LUCK in refusal.detail
    else:
        assert saves.prepare(fiend, AbilityScore.WISDOM, 15, "t").modifier is not None


def test_a_level_3_champion_makes_its_death_save() -> None:
    prepared = lifecycle.prepare(_dying(_pc("classes.fighter", 3, CHAMPION)))
    assert prepared.expression == "1d20"


def test_survivor_holds_the_death_save_from_fighter_18() -> None:
    refusal = _refusal(
        lambda: lifecycle.prepare(_dying(_pc("classes.fighter", 18, CHAMPION)))
    )
    # Indomitable (Fighter 9) is found first; Survivor is also held.
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    character = _pc("classes.fighter", 18, CHAMPION)
    assert character.index is not None
    assert saves.gained_by(character.index, CHAMPION + ".survivor", 18)
    assert not saves.gained_by(character.index, CHAMPION + ".survivor", 17)


def test_an_untyped_gain_level_keeps_the_hold() -> None:
    """Controlled negative: with the feature's progression entry removed, the
    level-3 Fiend refuses again rather than rolling past an unknown level."""
    index = real_index()
    record = index.records[LUCK]
    stripped = dataclasses.replace(
        record,
        components=tuple(
            dataclasses.replace(
                c,
                facts=tuple(
                    f for f in c.facts if not isinstance(f.fact, ProgressionEntryFact)
                ),
            )
            for c in record.components
        ),
    )
    untyped = dataclasses.replace(index, records={**index.records, LUCK: stripped})
    fiend = _pc("classes.warlock", 3, FIEND, index=untyped)
    refusal = _refusal(lambda: saves.prepare(fiend, AbilityScore.WISDOM, 15, "t"))
    assert LUCK in refusal.detail


@pytest.mark.parametrize(
    ("cls", "level", "sub", "holder"),
    [
        ("classes.paladin", 5, DEVOTION, False),
        ("classes.paladin", 6, DEVOTION, True),
        ("classes.paladin", 3, DEVOTION, False),
    ],
)
def test_an_aura_holder_is_found_only_once_it_has_an_aura(
    cls: str, level: int, sub: str, holder: bool
) -> None:
    assert bool(bystanders.aura_holders([_pc(cls, level, sub)])) is holder


# The same discovery for checks and Armor Class (the attack scan's subclass
# contributors are each paired with one gained at level 3 by the same
# subclass, so a level-3 holder refuses there either way).

LORE = "classes.bard.college_of_lore"
HUNTER = "classes.ranger.hunter"


@pytest.mark.parametrize(
    ("cls", "sub", "feature", "gained"),
    [
        ("classes.bard", LORE, f"{LORE}.peerless_skill", 14),
        ("classes.warlock", FIEND, LUCK, 6),
    ],
)
def test_a_check_contributor_is_held_from_its_gain_level(
    cls: str, sub: str, feature: str, gained: int
) -> None:
    from afterworlds.pipeline.rpg import checks

    for level in (3, gained - 1, gained):
        pc = _pc(cls, level, sub)
        assert pc.index is not None
        held = checks._features(
            pc.stored.state, pc.index, checks.CHECK_CONTRIBUTING_FEATURES
        )
        assert (feature in held) is (level >= gained), level


def test_a_level_3_fiend_makes_its_check() -> None:
    from afterworlds.pipeline.rpg import checks

    for level, refused in ((3, False), (6, True)):
        pc = _pc("classes.warlock", level, FIEND)
        assert pc.index is not None
        call = partial(
            checks._refuse_contributors,
            pc,
            pc.stored.state,
            pc.index,
            AbilityScore.CHARISMA,
        )
        if refused:
            assert LUCK in _refusal(call).detail
        else:
            call()


def test_a_level_3_hunters_armor_class_is_read() -> None:
    """Defensive Tactics (Ranger 7) no longer refuses attacks against a
    level-3 Hunter; from level 7 it does."""
    from afterworlds.pipeline.rpg import defense

    tactics = f"{HUNTER}.defensive_tactics"
    early = _pc("classes.ranger", 3, HUNTER)
    assert early.index is not None
    defense._character_ac(early, early.index)
    late = _pc("classes.ranger", 7, HUNTER)
    assert late.index is not None
    assert tactics in _refusal(lambda: defense._character_ac(late, late.index)).detail  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 2. Saves an external aura could change
# ---------------------------------------------------------------------------


def _edge(subject: Any, **kw: Any) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="begin_turn",
        subject=_ref(subject),
        **kw,
    )


ZOMBIES = ("monsters.zombies.zombie", "monsters.zombies.ogre_zombie")


def _zombie(template: str = ZOMBIES[0]) -> TurnCreature:
    return _creature(template, hp=15)


def _key(subject: Any) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def test_a_dying_subjects_turn_brings_its_death_save() -> None:
    wizard = _pc("classes.wizard", 3)
    down = _dying(wizard)
    assert bystanders.zero_hp_savers(_edge(down), down, {}) == [_key(down)]
    assert bystanders.zero_hp_savers(_edge(wizard), wizard, {}) == []


def test_a_raging_relentless_holder_may_save_at_zero() -> None:
    wolf = _creature()
    subjects = {_key(wolf): wolf}
    raging = _barbarian(level=11, raging=True)
    calm = _barbarian(level=11)
    early = _barbarian(level=3, raging=True)  # Relentless Rage is level 11
    for target, saves_at_zero in ((raging, True), (calm, False), (early, False)):
        found = bystanders.zero_hp_savers(_bite(wolf, target), target, subjects)
        assert (found == [_key(target)]) is saves_at_zero


@pytest.mark.parametrize("template", ZOMBIES)
def test_an_undead_fortitude_target_may_save_at_zero(template: str) -> None:
    from afterworlds.pipeline.rpg import damage

    zombie, wolf, wizard = _zombie(template), _creature(), _pc("classes.wizard", 3)
    assert damage.undead_fortitude(zombie) is not None, template
    subjects = {_key(zombie): zombie, _key(wolf): wolf}
    assert bystanders.zero_hp_savers(_bite(wolf, zombie), wizard, subjects) == [
        _key(zombie)
    ]
    assert bystanders.zero_hp_savers(_bite(zombie, wolf), wizard, subjects) == []


def test_a_troll_at_zero_makes_no_death_save_to_cover() -> None:
    """Its Regeneration settles its 0 as its turn begins (it regenerates or
    dies), so there is no death save an aura could change."""
    troll = _down(TROLL, treatment=CHARACTER)
    assert lifecycle.dying(troll)
    assert (
        bystanders.zero_hp_savers(
            _edge(troll), _pc("classes.wizard", 3), {_key(troll): troll}
        )
        == []
    )


def test_the_forced_saver_list_is_unchanged() -> None:
    """Other consumers of ``savers()`` (the player-roll pause, sunlight) keep
    reading forced saves only."""
    down = _dying(_pc("classes.wizard", 3))
    assert D20RulesSystemAdapter().savers(_edge(down), down, {}) == []


# ---------------------------------------------------------------------------
# The real route: the service's aura check, before any die
# ---------------------------------------------------------------------------


def _death_dice() -> MagicMock:
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(12,), chosen=12
    )
    return dice


def _turn(
    sheet: TurnCharacter,
    proposal: RollProposal,
    holders: list[TurnCharacter],
    document: TurnCoordination | None = None,
    subjects: tuple[Any, ...] = (),
) -> tuple[Any, MagicMock]:
    by_id = {str(s.subject_id): s for s in subjects}
    dice = _death_dice()
    loader = (
        actor_turn(subjects[0])
        if document is None
        else lambda _story: StoredCoordination(_STORY_ID, 1, document)
    )
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=loader,
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: holders,
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_FakeProvider([proposal.model_dump(mode="json", exclude_none=True)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return result, dice


def _refused_turn(*args: Any, **kw: Any) -> tuple[AdjudicationRefusal, MagicMock]:
    dice: MagicMock | None = None

    def run() -> None:
        nonlocal dice
        _, dice = _turn(*args, **kw)

    refusal = _refusal(run)
    return refusal, dice or MagicMock()


PALADIN = 6


def _paladin() -> TurnCharacter:
    return _pc("classes.paladin", PALADIN)


def _unexecuted_paladin() -> TurnCharacter:
    """A Paladin 6 whose Aura of Protection is not executable here: recorded
    C25 under an override that keeps its exact payload, so it is not the
    certified authority (superseded C24 left it untyped). The holds that
    refused it on C24 refuse it here (#231 M1)."""
    from afterworlds.pipeline.rpg import auras
    from tests.pipeline.rpg.test_award_aura_certification import _feature_overridden

    return _pc("classes.paladin", PALADIN, index=_feature_overridden(auras.PROTECTION))


def _barbarian_11(raging: bool = False) -> TurnCharacter:
    """A legal Barbarian 11: its subclass recorded from level 3 (the SRD's
    Berserker, #231 AC2), so it holds Retaliation."""
    found = _barbarian(level=11, raging=raging)
    return _with_state(found, classes=berserker(found))


def _reaction_spent(wolf: TurnCreature, hero: TurnCharacter) -> TurnCoordination:
    """The wolf's begun encounter turn with *hero*'s Reaction already taken:
    Retaliation cannot answer the bite, so the save's aura check is reached
    (the AC1 comparison's and the sequence test's state)."""
    it, me = mastery.reference(wolf), mastery.reference(hero)
    order = tuple(InitiativeEntry(subject=s, total=t) for s, t in ((it, 20), (me, 10)))
    document = TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=order))
    document, _ = coordination.apply_edge(document, "begin", it, begun_this_turn=False)
    document, _ = coordination.take_reaction(document, me)
    return document


@pytest.mark.parametrize(
    ("named", "kind"),
    [
        (None, RefusalKind.MISSING_STATE),
        ("holder", RefusalKind.UNSUPPORTED_CAPABILITY),  # its aura unexecuted
        ("executed", None),  # recorded C25: the save takes the bonus
    ],
)
def test_a_death_save_an_aura_covers_refuses_before_any_die(
    named: str | None, kind: RefusalKind | None
) -> None:
    paladin = _unexecuted_paladin() if named == "holder" else _paladin()
    down = _dying(_pc("classes.wizard", 3))
    in_range = None if named is None else (_ref(paladin),)
    if kind is None:
        result, rolled = _turn(
            down,
            _edge(down, auras_in_range=in_range),
            [paladin],
            document=TurnCoordination(),
            subjects=(down,),
        )
        assert rolled.roll.called
        [record] = result.proposals
        saved = json.loads(record.modifiers_json)
        assert saved["aura_holder"] == str(paladin.subject_id), saved
        assert saved["aura_of_protection"] >= 1
        return
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, _ref: down,
            coordination_loader=lambda _story: StoredCoordination(
                _STORY_ID, 1, TurnCoordination()
            ),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [paladin],
        ).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            down,
            dice,
            provider=_FakeProvider(
                [
                    _edge(down, auras_in_range=in_range).model_dump(
                        mode="json", exclude_none=True
                    )
                ]
            ),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )
    assert caught.value.kind is kind, caught.value
    dice.roll.assert_not_called()


@pytest.mark.parametrize(
    ("holders", "in_range"),
    [
        ("paladin", ()),  # out of range, or not the saver's ally
        ("paladin_5", None),  # no aura yet: nothing to name
        ("none", None),
    ],
)
def test_a_death_save_no_aura_covers_is_rolled(
    holders: str, in_range: tuple[SubjectRef, ...] | None
) -> None:
    found = {
        "paladin": [_paladin()],
        "paladin_5": [_pc("classes.paladin", 5)],
        "none": [],
    }[holders]
    down = _dying(_pc("classes.wizard", 3))
    result, dice = _turn(
        down,
        _edge(down, auras_in_range=in_range),
        found,
        document=TurnCoordination(),
        subjects=(down,),
    )
    assert dice.roll.called  # the death save was rolled
    assert result is not None


@pytest.mark.parametrize(
    ("named", "kind"),
    [(None, RefusalKind.MISSING_STATE), ("holder", RefusalKind.UNSUPPORTED_CAPABILITY)],
)
def test_relentless_rages_save_an_aura_covers_refuses_before_any_die(
    named: str | None, kind: RefusalKind
) -> None:
    """Named, an unexecuted aura refuses; executed on recorded C25 the save
    takes its bonus (``test_auras.py``'s Relentless Rage cases)."""
    paladin = _unexecuted_paladin() if named == "holder" else _paladin()
    wolf = _creature()
    raging = _barbarian_11(raging=True)
    in_range = None if named is None else (_ref(paladin),)
    refusal, dice = _refused_turn(
        raging,
        _bite(wolf, raging, auras_in_range=in_range),
        [paladin],
        document=_reaction_spent(wolf, raging),
        subjects=(wolf, raging),
    )
    assert refusal.kind is kind, refusal
    dice.roll.assert_not_called()


@pytest.mark.parametrize("template", ZOMBIES)
@pytest.mark.parametrize(
    ("named", "kind"),
    [
        (None, RefusalKind.MISSING_STATE),
        ("holder", RefusalKind.UNSUPPORTED_CAPABILITY),
        ("none", None),  # no aura covers it: the bite resolves
    ],
)
def test_undead_fortitudes_save_an_aura_covers_refuses_before_any_die(
    template: str, named: str | None, kind: RefusalKind | None
) -> None:
    paladin = _unexecuted_paladin() if named == "holder" else _paladin()
    wolf, zombie = _creature(), _zombie(template)
    wizard = _pc("classes.wizard", 3)
    in_range = {None: None, "holder": (_ref(paladin),), "none": ()}[named]
    bite = _bite(wolf, zombie, auras_in_range=in_range)
    if kind is None:
        result, dice = _turn(wizard, bite, [paladin], subjects=(wolf, zombie))
        assert dice.roll.called and result is not None
        return
    refusal, dice = _refused_turn(wizard, bite, [paladin], subjects=(wolf, zombie))
    assert refusal.kind is kind, refusal
    dice.roll.assert_not_called()


def test_a_holder_whose_aura_cannot_change_a_death_save_is_no_question() -> None:
    """Inapplicable control: a Bard 7's Countercharm only touches saves
    against Charmed or Frightened, so the death save is rolled with it
    unnamed, or named."""
    bard = _pc("classes.bard", 7)
    assert bystanders.aura_holders([bard]) == [bard]
    down = _dying(_pc("classes.wizard", 3))
    for in_range in (None, (_ref(bard),)):
        result, dice = _turn(
            down,
            _edge(down, auras_in_range=in_range),
            [bard],
            document=TurnCoordination(),
            subjects=(down,),
        )
        assert dice.roll.called and result is not None


def test_a_dying_paladins_own_aura_is_inactive_at_its_death_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A holder's own aura is the death-save seam's, not an external one.
    "The aura is inactive while you have the Incapacitated condition"
    (classes.md:5623): a dying Paladin is Incapacitated by an untimed
    Unconscious, so its death save rolls with no aura question. Removal
    control: with that switch bypassed, the hold naming the aura refuses
    before any die, so the roll is the switch's, not an omission.

    On recorded C25 the aura executes: the death save rolls with none of its
    own bonus, and with the Incapacitated switch bypassed
    (:func:`.auras.active`) it would carry it, so its absence is the
    switch's. The hold's removal control runs on an unexecuted aura."""
    from afterworlds.pipeline.rpg import auras

    down = _dying(_paladin())
    result, dice = _turn(
        down, _edge(down), [down], document=TurnCoordination(), subjects=(down,)
    )
    assert dice.roll.called and result is not None
    [record] = result.proposals
    assert "aura_of_protection" not in json.loads(record.modifiers_json)
    with monkeypatch.context() as switched:
        switched.setattr(auras, "active", lambda _h: True)
        result, _ = _turn(
            down, _edge(down), [down], document=TurnCoordination(), subjects=(down,)
        )
        [record] = result.proposals
        assert "aura_of_protection" in json.loads(record.modifiers_json)

    down = _dying(_unexecuted_paladin())
    result, dice = _turn(
        down, _edge(down), [down], document=TurnCoordination(), subjects=(down,)
    )
    assert dice.roll.called and result is not None
    monkeypatch.setattr(bystanders, "settled_incapacitated", lambda _s: False)
    refusal, dice = _refused_turn(
        down, _edge(down), [down], document=TurnCoordination(), subjects=(down,)
    )
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    assert "aura_of_protection" in refusal.detail
    dice.roll.assert_not_called()


def test_a_turn_after_a_drop_earlier_in_the_turn_is_guarded() -> None:
    """A wizard the wolf's bite could drop to 0 isn't dying when the Turn is
    read, yet its ``begin_turn`` later in the Turn may bring a death save:
    the aura question is asked before any die. (A monster that dies at 0
    makes none: ``test_masteries``' pushed wolf needs no answer.)"""
    paladin, wolf, wizard = _paladin(), _creature(), _pc("classes.wizard", 3)

    def edge(operation: str, subject: Any) -> dict[str, Any]:
        return RollProposal(
            check_label=operation,
            subsystem_tag="turn",
            visibility=RollVisibility.SHOWN,
            operation=operation,
            subject=_ref(subject),
        ).model_dump(mode="json", exclude_none=True)

    bite = _bite(wolf, wizard).model_dump(mode="json", exclude_none=True)
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, _ref: wolf,
            coordination_loader=actor_turn(wolf),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [paladin],
        ).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            dice,
            provider=_FakeProvider(
                [bite, edge("end_turn", wolf), edge("begin_turn", wizard)]
            ),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE, caught.value
    assert str(paladin.subject_id) in caught.value.detail
    dice.roll.assert_not_called()


def test_a_calm_barbarian_bitten_needs_no_aura_answer() -> None:
    """Inapplicable control: not raging, no zero-HP save, so the bite
    resolves with the Paladin's aura unnamed."""
    paladin, wolf = _paladin(), _creature()
    calm = _barbarian_11()
    result, dice = _turn(
        calm,
        _bite(wolf, calm),
        [paladin],
        document=_reaction_spent(wolf, calm),
        subjects=(wolf, calm),
    )
    assert dice.roll.called and result is not None


def test_a_hidden_roll_is_guarded_the_same_way() -> None:
    paladin, wolf = _paladin(), _creature()
    raging = _barbarian_11(raging=True)
    hidden = _bite(wolf, raging).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    refusal, dice = _refused_turn(
        raging,
        hidden,
        [paladin],
        document=_reaction_spent(wolf, raging),
        subjects=(wolf, raging),
    )
    assert refusal.kind is RefusalKind.MISSING_STATE
    dice.roll.assert_not_called()


def test_an_unread_aura_holder_refuses_rather_than_omits() -> None:
    paladin, wolf = _paladin(), _creature()
    raging = _barbarian_11(raging=True)
    unread = dataclasses.replace(paladin, index=None)
    refusal, dice = _refused_turn(
        raging,
        _bite(wolf, raging, auras_in_range=()),
        [unread],
        document=_reaction_spent(wolf, raging),
        subjects=(wolf, raging),
    )
    assert refusal.kind is RefusalKind.MISSING_AUTHORITY
    dice.roll.assert_not_called()
