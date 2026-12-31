"""CRD Issue 15d, AC2 -- Experience Points awarded and a level gained
(``rpg_sheet.award_experience`` / ``rpg_sheet.advance``), on a real database
with the selected package's records behind the binding (the recorded C19
successor; C15's prerequisite, C14's table and C13's Hit Point facts carried
unchanged).

What is proved: eligibility comes from the bound Character Advancement table
(no threshold in code); the GameMaster's award adds to the total once per
Turn; a level is gained one per confirmed request, with the fixed value, a
die the server rolls only on confirmation, or under ``player_rolls`` a die
the player rolls against a request stored before the result; a maximum from
the C13 rules (minimum 1 after Constitution), one more Hit Point Die and the
counters the class states; a level in either class of a multiclass sheet;
a first level in a new class under the bound C15 prerequisite (Monk, whose
entry grants and level 1 features need nothing unrecordable, and Barbarian,
whose Weapon Mastery kinds the player chooses with the gain);
no die result is rolled or accepted twice on a retry; every refusal (below
the threshold, a level this path cannot record, an unmet prerequisite or an
unrecordable new-class grant, an illegal
maximum, a stale or repeated request, a turn in progress, a result outside
an open request or its die) writes nothing. No inventory row closes here.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ClassPrimaryAbilityFact,
    DieSize,
    LevelCount,
    MulticlassPrerequisiteFact,
    WeaponCategory,
    WeaponMasteryChoiceFact,
    WeaponPropertyFact,
    WeaponRangeClassFact,
)
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    ChoiceRecord,
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    HitPointGain,
    HitPoints,
    OriginSelection,
    RecordChoice,
    SenseGrant,
    UsageCounter,
    VocabularyChoice,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.rpg import (
    advancement,
    checks,
    defense,
    grants,
    proficiency_legality,
    saves,
    tactical,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.spatial_turn import JUMPER, jumper_typed
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    FailureCode,
    InvalidStateError,
    StaleRevisionError,
)
from tests.pipeline.rpg.c28_species import c27_species, family, without_at
from tests.pipeline.rpg.test_bounded_checks import _proposal as check_proposal
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    ELF,
    choice,
    complete_character,
    counters_for,
    real_index,
    with_legal_grants,
    with_totals,
)
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import (
    FIGHTER,
    FIXED,
    LEVEL_1,
    NO_RULE,
    fighter,
)

Seeder = Callable[..., None]
ROGUE = "classes.rogue"
BARBARIAN = "classes.barbarian"
ORC = "character_origins.orc"
CREATION = GrantSource(record_key="character_creation.character_creation")
TURN = UUID("33333333-3333-3333-3333-333333333333")


class Dice:
    """A die that always shows *face*, and records each expression asked."""

    def __init__(self, face: int) -> None:
        self.face = face
        self.asked: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.asked.append(expression)
        return DiceResult(
            expression=expression, raw_rolls=(self.face,), chosen=self.face
        )


def with_xp(state: Dnd5eCharacterState, xp: int) -> Dnd5eCharacterState:
    return state.model_copy(update={"experience_points": xp})


def as_orc(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* (an Elf from the builders) as an Orc: its species, Speed and
    Darkvision re-sourced, the Elven Lineage choice dropped."""
    orc = GrantSource(record_key=ORC)
    return state.model_copy(
        update={
            "species": OriginSelection(record_key=ORC),
            "choices": (),
            "languages": tuple(
                g.model_copy(update={"source": CREATION}) for g in state.languages or ()
            ),
            "speeds": tuple(
                g.model_copy(
                    update={"source": orc.model_copy(update={"component_key": "speed"})}
                )
                for g in state.speeds or ()
            ),
            "senses": (
                SenseGrant(
                    sense_record_key="glossary.darkvision",
                    range_feet=120,
                    source=orc.model_copy(update={"component_key": "darkvision"}),
                ),
            ),
        }
    )


def advance(
    table: Table,
    story: UUID,
    class_key: str = FIGHTER,
    method: str = "fixed",
    *,
    revision: int = 1,
    confirm: bool = True,
    dice: Dice | None = None,
    roll: int | None = None,
    weapon_mastery: tuple[str, ...] = (),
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
            weapon_mastery=weapon_mastery,
        )


def refused(table: Table, story: UUID, *args: object, **kwargs: object) -> str:
    with pytest.raises(InvalidStateError) as caught:
        advance(table, story, *args, **kwargs)  # type: ignore[arg-type]
    return " ".join(f.detail for f in caught.value.failures)


def held(offers: tuple[rpg_sheet.LevelOffer, ...]) -> list[rpg_sheet.LevelOffer]:
    """The offers of a further level in a class held (a new class is level 1)."""
    return [o for o in offers if o.class_level > 1]


def events(table: Table, story: UUID) -> list[tuple[str, int, str | None, dict]]:  # type: ignore[type-arg]
    with table.factory() as s:
        rows = s.scalars(
            sa.select(RpgSheetAdvancementORM)
            .where(RpgSheetAdvancementORM.story_id == str(story))
            .order_by(RpgSheetAdvancementORM.sequence)
        ).all()
        return [(r.kind, r.sheet_revision, r.turn_id, r.payload) for r in rows]


def pending_id(table: Table, story: UUID) -> str:
    """The id of the story's last ``pending`` event."""
    with table.factory() as s:
        event_id = s.scalars(
            sa.select(RpgSheetAdvancementORM.event_id)
            .where(
                RpgSheetAdvancementORM.story_id == str(story),
                RpgSheetAdvancementORM.kind == "pending",
            )
            .order_by(RpgSheetAdvancementORM.sequence.desc())
        ).first()
    assert event_id is not None
    return event_id


def set_dice(table: Table, story: UUID, dice: DiceHandling) -> None:
    with table.factory() as s, s.begin():
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        update_rpg_session_state(s, rpg.model_copy(update={"dice_handling": dice}))


def award(
    table: Table, story: UUID, amount: int, *, revision: int = 1, turn: UUID = TURN
) -> None:
    with table.factory() as s, s.begin():
        rpg_sheet.award_experience(
            s,
            story,
            rpg_sheet.ExperienceAward(amount=amount, reason="Drove off the ghouls"),
            turn_id=turn,
            expected_revision=revision,
            now=NOW,
        )


# ---------------------------------------------------------------------------
# The bound table, and which class levels this path records
# ---------------------------------------------------------------------------


def test_thresholds_are_the_bound_tables() -> None:
    table = advancement.thresholds(real_index())
    assert table is not None and len(table) == 20
    # The SRD's printed column (character-creation.md "Level Advancement").
    assert table[:5] == (0, 300, 900, 2700, 6500) and table[-1] == 355000
    assert [advancement.reached_level(table, xp) for xp in (0, 299, 300, 6500)] == [
        1,
        1,
        2,
        5,
    ]
    assert advancement.reached_level(table, 10**9) == 20


@pytest.mark.parametrize(
    "class_key",
    sorted(k for k, r in real_index().records.items() if r.kind.value == "class"),
)
def test_only_reviewed_class_levels_are_gained(class_key: str) -> None:
    """The whole membership check, levels 2 to 5 of every class: a level is
    admitted exactly when it is reviewed and the bound package states the
    reviewed entitlements; everything else is refused with a reason. (An Orc,
    whose species grants nothing at these character levels.)"""
    index = real_index()
    for level in range(2, 6):
        state = as_orc(complete_character(index, class_key, level - 1))
        refusal = advancement.gain_refusal(index, state, class_key)
        if (class_key, level) == (ROGUE, 3):
            # Its one subclass is held by name (Thief's Jumper) until the
            # binding types Jumper as movement applies it (C28 does); a binding
            # recording it as prose, as C27 did, still refuses the level.
            assert jumper_typed(index)
            prose = without_at(
                index, (JUMPER,), lambda f: family(f) == "ability_substitution"
            )
            held = advancement.gain_refusal(prose, state, class_key)
            assert held is not None and "Jumper" in held
        admitted = (class_key, level) in advancement.REVIEWED_LEVELS
        assert (refusal is None) == admitted, (class_key, level, refusal)


def test_an_unreviewed_entitlement_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative control: drop one entitlement from a reviewed level and the
    level the bound package states is refused, naming it."""
    index = real_index()
    state = complete_character(index, FIGHTER, 1)
    assert advancement.gain_refusal(index, state, FIGHTER) is None
    reviewed = dict(advancement.REVIEWED_LEVELS)
    reviewed[(FIGHTER, 2)] = reviewed[(FIGHTER, 2)] - {"classes.fighter.action_surge"}
    monkeypatch.setattr(advancement, "REVIEWED_LEVELS", reviewed)
    refusal = advancement.gain_refusal(index, state, FIGHTER)
    assert refusal is not None and "action surge" in refusal


def _levels(
    state: Dnd5eCharacterState, fighter_level: int, rogue_level: int
) -> Dnd5eCharacterState:
    classes = [
        ClassLevel(class_record_key=FIGHTER, level=fighter_level, hit_die=DieSize.D10)
    ]
    if rogue_level:
        classes.append(
            ClassLevel(class_record_key=ROGUE, level=rogue_level, hit_die=DieSize.D8)
        )
    return state.model_copy(update={"classes": tuple(classes)})


#: Reviewed class levels reaching each character level 2 to 5: (Fighter,
#: Rogue) held, and the class gained.
_REACHING = {
    2: (1, 0, FIGHTER),
    3: (1, 1, FIGHTER),
    4: (2, 1, ROGUE),
    5: (4, 0, FIGHTER),
}


@pytest.mark.parametrize(
    "species",
    sorted(k for k, r in real_index().records.items() if r.kind.value == "species"),
)
def test_a_species_grant_at_the_character_level_reached_is_admitted_and_named(
    species: str,
) -> None:
    """CRD Issue 15d M2 (P0-02, contract-notes section 3): every species the
    bound package states is reviewed, and a class level that is otherwise
    admitted is gained at every character level. Where the level reached
    brings a species grant (character-origins.md: Elven Lineage and Fiendish
    Legacy at 3 and 5, Draconic Flight and Large Form at 5), the gain names
    it and nothing else; no other level names one."""
    _species_gains(real_index(), species, None)
    assert {
        s for s, grants in advancement.SPECIES_LEVEL_GRANTS.items() if 3 in grants
    } == {ELF, "character_origins.tiefling"}


@pytest.mark.parametrize(
    "species", ["character_origins.dragonborn", "character_origins.goliath"]
)
def test_a_species_trait_the_release_does_not_type_is_named_held(species: str) -> None:
    """Negative control for the selected release's usable Draconic Flight and
    Large Form: on a binding typing neither (as C27), level 5 still gains,
    and names the trait held."""
    _species_gains(
        c27_species(real_index()), species, "it is not typed under this rules release"
    )


def _species_gains(index: AuthorityIndex, species: str, trait_hold: str | None) -> None:
    """Each character level 2 to 5 is gained, naming only the species grant
    it reaches: a spell held (M3), any other grant held by *trait_hold*, or
    usable when that is ``None``."""
    assert species in advancement.SPECIES_LEVEL_GRANTS
    base = complete_character(index, FIGHTER).model_copy(
        update={"species": OriginSelection(record_key=species)}
    )
    for total, (fighter_level, rogue_level, gained) in _REACHING.items():
        state = _levels(base, fighter_level, rogue_level).model_copy(
            update={
                "level_history": (FIGHTER,) * fighter_level + (ROGUE,) * rogue_level,
                "hit_point_gains": (LEVEL_1, *(FIXED,) * (total - 2)),
            }
        )
        assert advancement.gain_refusal(index, state, gained) is None, (species, total)
        _, told = advancement.gained(index, state, gained, FIXED)
        granted = advancement.SPECIES_LEVEL_GRANTS[species].get(total)
        if species == ELF and granted is not None:
            # The builders' Elf records the High Elf lineage: its exact spell.
            granted = f"{('Detect Magic', 'Misty Step')[total == 5]} ({granted})"
        hold = (
            "it is a spell, and spellcasting is not supported yet (M3)"
            if granted is not None and "spell" in granted
            # C28 types Draconic Flight and Large Form (#231 M2): usable.
            else trait_hold
        )
        named = [t for t in told if t.startswith("Character level")]
        assert named == (
            []
            if granted is None
            else [
                f"Character level {total} brings {granted} from this character's "
                + (f"species; using it is held: {hold}" if hold else "species")
            ]
        ), (species, total)


def test_an_unreviewed_species_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative control: a species the review does not list is refused at
    every character level, not admitted by default."""
    index = real_index()
    state = as_orc(complete_character(index, FIGHTER, 1))
    assert advancement.gain_refusal(index, state, FIGHTER) is None
    reviewed = dict(advancement.SPECIES_LEVEL_GRANTS)
    del reviewed[ORC]
    monkeypatch.setattr(advancement, "SPECIES_LEVEL_GRANTS", reviewed)
    refusal = advancement.gain_refusal(index, state, FIGHTER)
    assert refusal is not None and "has not been reviewed" in refusal


@pytest.mark.parametrize(
    ("touched", "named"),
    [
        (FIGHTER, "fighter"),
        ("classes.fighter.action_surge", "action surge"),
        (ORC, "species"),
    ],
)
def test_an_override_on_a_reviewed_record_is_refused(touched: str, named: str) -> None:
    """The reviewed rosters are the source records' meaning: an applied
    override on the class, a reviewed feature of the level gained, or the
    species refuses the gain, before any die."""
    index = real_index()
    state = as_orc(complete_character(index, FIGHTER, 1))
    assert advancement.gain_refusal(index, state, FIGHTER) is None
    changed = dataclasses.replace(index, overridden=frozenset({touched}))
    refusal = advancement.gain_refusal(changed, state, FIGHTER)
    assert refusal is not None and "override" in refusal and named in refusal


def test_an_unrelated_override_does_not_block_a_gain() -> None:
    """Positive control: overrides on another class, another level's feature,
    another species and a shared rule leave the Orc Fighter's level 2 gain
    admitted."""
    index = real_index()
    state = as_orc(complete_character(index, FIGHTER, 1))
    unrelated = {ROGUE, "classes.fighter.extra_attack", ELF, "play.d20_tests"}
    assert all(index.record(k) is not None for k in unrelated)
    changed = dataclasses.replace(index, overridden=frozenset(unrelated))
    assert advancement.gain_refusal(changed, state, FIGHTER) is None


# ---------------------------------------------------------------------------
# Eligibility on the player's view
# ---------------------------------------------------------------------------


def test_below_the_threshold_no_level_is_offered(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 299))
    found = review(table, story)
    assert (found.next_level_at, found.reached_level, found.offers) == (300, 1, ())
    assert found.advancement_blockers == (
        "Level 2 needs 300 Experience Points; this character has 299. "
        "Experience Points are awarded by the GameMaster in play.",
    )
    assert "needs 300" in refused(table, story)


def test_a_binding_without_the_table_offers_no_level(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(
        table, srd_content, with_xp(fighter((LEVEL_1,), 11), 300), NO_RULE
    )
    found = review(table, story)
    assert found.next_level_at is None and found.reached_level is None
    assert "Character Advancement table" in found.advancement_blockers[0]
    assert "Character Advancement table" in refused(table, story)
    assert reloaded(table, sheet)[0] == 1


# ---------------------------------------------------------------------------
# Gaining a level
# ---------------------------------------------------------------------------


def test_a_fighter_gains_level_2_with_the_fixed_value(
    table: Table, srd_content: Seeder
) -> None:
    old = with_xp(fighter((LEVEL_1,), 11, current=9), 300)
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.advancement_blockers == () and found.reached_level == 2
    assert [
        (o.class_record_key, o.class_level, o.die, o.fixed_allowed, o.refusal)
        for o in held(found.offers)
    ] == [(FIGHTER, 2, "d10", True, None)]
    dice = Dice(10)
    preview = advance(table, story, confirm=False, dice=dice)
    assert (preview.maximum_from, preview.maximum_to, preview.roll) == (11, 18, None)
    assert reloaded(table, sheet) == (1, old) and dice.asked == []
    done = advance(table, story, dice=dice)
    assert done == preview and dice.asked == []
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    # Steps 1 and 2: the class level, the gain and its die; current HP stays.
    assert state.classes == (
        ClassLevel(class_record_key=FIGHTER, level=2, hit_die=DieSize.D10),
    )
    assert state.level_history == (FIGHTER, FIGHTER)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert (state.hit_points.maximum, state.hit_points.current) == (18, 9)
    assert state.hit_point_dice == (
        HitPointDicePool(die=DieSize.D10, total=2, expended=0),
    )
    # Step 3: Action Surge's use, as the progression states it at level 2.
    surge = [c for c in state.usage_counters or () if "action_surge" in c.counter_id]
    assert [(c.entitlement_key, c.maximum, c.expended) for c in surge] == [
        ("classes.fighter.action_surge", 1, 0)
    ]
    index = real_index()
    assert validation.validate_character(index, state) == ()
    assert validation.character_readiness(index, state) == ()
    # Nothing else on the sheet moved.
    untouched = {"classes", "level_history", "hit_point_gains", "hit_points"}
    untouched |= {"hit_point_dice", "usage_counters"}
    assert state.model_dump(exclude=untouched) == old.model_dump(exclude=untouched)
    ((kind, at, turn, payload),) = events(table, story)
    assert (kind, at, turn) == ("advanced", 1, None)
    assert payload["hit_point_gain"] == {"method": "fixed", "roll": None}
    assert payload["before"]["hit_points"]["maximum"] == 11
    assert payload["after"]["hit_points"]["maximum"] == 18
    # A repeated request is stale and changes nothing; the next level waits.
    with pytest.raises(StaleRevisionError):
        advance(table, story)
    assert reloaded(table, sheet)[0] == 2
    assert review(table, story).advancement_blockers == (
        "Level 3 needs 900 Experience Points; this character has 300. "
        "Experience Points are awarded by the GameMaster in play.",
    )


def test_a_rolled_die_is_rolled_once_by_the_server_with_a_minimum_of_1(
    table: Table, srd_content: Seeder
) -> None:
    """Constitution 6 (-2): level 1 is 10 - 2 = 8, and a 1 on the d10 is
    raised to the minimum gain of 1, not -1."""
    frail = fighter((LEVEL_1,), 8)
    assert frail.ability_scores is not None
    frail = frail.model_copy(
        update={
            "ability_scores": frail.ability_scores.model_copy(
                update={"constitution": 6}
            )
        }
    )
    story, sheet = in_story(table, srd_content, with_xp(frail, 300))
    assert review(table, story).problems == ()
    dice = Dice(1)
    preview = advance(table, story, method="rolled", confirm=False, dice=dice)
    assert (preview.roll, preview.maximum_to) == (None, None) and dice.asked == []
    assert reloaded(table, sheet)[0] == 1
    done = advance(table, story, method="rolled", dice=dice)
    assert dice.asked == ["1d10"] and (done.roll, done.maximum_to) == (1, 9)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    assert state.hit_point_gains == (LEVEL_1, HitPointGain(method="rolled", roll=1))
    assert state.hit_points.maximum == 9
    ((_, _, _, payload),) = events(table, story)
    assert payload["hit_point_gain"] == {"method": "rolled", "roll": 1}
    assert payload["rolled_by"] == "server"
    # The die is not rolled again: the same request is stale.
    with pytest.raises(StaleRevisionError):
        advance(table, story, method="rolled", dice=dice)
    assert dice.asked == ["1d10"]


def test_a_server_die_lost_with_its_transaction_is_never_seen(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``ai_rolls``: a failure after the roll rolls the whole request back and
    returns no result, so a retry is the first result the player sees."""
    story, sheet = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 300))

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(rpg_sheet, "revise_character", fail)
    dice = Dice(2)
    with pytest.raises(RuntimeError):
        advance(table, story, method="rolled", dice=dice)
    assert dice.asked == ["1d10"]
    assert reloaded(table, sheet)[0] == 1 and events(table, story) == []
    monkeypatch.undo()
    done = advance(table, story, method="rolled", dice=Dice(7))
    assert done.roll == 7 and reloaded(table, sheet)[0] == 2


def test_a_player_rolled_die_is_requested_first_and_used_once(
    table: Table, srd_content: Seeder
) -> None:
    """``player_rolls``: the request is stored before any result; retrying it
    returns the same request; while it is open the fixed value, another
    class and a premature or impossible result are refused; the result is
    used once, and the same submission again is stale."""
    old = with_xp(fighter((LEVEL_1,), 11, current=9), 300)
    story, sheet = in_story(table, srd_content, old)
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    (offer,) = held(review(table, story).offers)
    assert (offer.fixed_allowed, offer.rolled_by) == (True, "player")
    dice = Dice(10)
    # A result before any request is refused; so is one in a preview.
    assert "requested first" in refused(table, story, method="rolled", roll=4)
    assert events(table, story) == []
    preview = advance(table, story, method="rolled", confirm=False, dice=dice)
    assert (preview.roll, preview.maximum_to) == (None, None)
    assert events(table, story) == []
    # Commit the method: one ``pending`` event, the sheet unchanged.
    for _ in range(2):  # a retry returns the same request
        requested = advance(table, story, method="rolled", dice=dice)
        assert (requested.roll, requested.maximum_to) == (None, None)
    payload = {"class_record_key": FIGHTER, "class_level": 2, "level": 2, "die": "d10"}
    assert events(table, story) == [("pending", 1, None, payload)]
    assert reloaded(table, sheet) == (1, old)
    assert review(table, story).die_request == rpg_sheet.DieRequest(
        **payload, event_id=pending_id(table, story)
    )
    # While it is open: no fixed value, no impossible face, no preview roll.
    assert "enter the result you rolled" in refused(table, story)
    for face in (0, 11):
        assert "1 to 10" in refused(table, story, method="rolled", roll=face)
    assert "requested first" in refused(
        table, story, method="rolled", roll=4, confirm=False
    )
    assert len(events(table, story)) == 1 and reloaded(table, sheet)[0] == 1
    done = advance(table, story, method="rolled", roll=4, dice=dice)
    assert (done.roll, done.maximum_to) == (4, 11 + 4 + 1)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_point_gains == (
        LEVEL_1,
        HitPointGain(method="rolled", roll=4),
    )
    kinds = [
        (kind, payload.get("rolled_by")) for kind, *_, payload in events(table, story)
    ]
    assert kinds == [("pending", None), ("advanced", "player")]
    # The same result again is stale; a different one cannot replace it.
    for face in (4, 9):
        with pytest.raises(StaleRevisionError):
            advance(table, story, method="rolled", roll=face)
    assert review(table, story).die_request is None
    assert dice.asked == [] and len(events(table, story)) == 2


def test_an_open_request_keeps_the_players_die_when_dice_change_hands(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 300))
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    advance(table, story, method="rolled")
    set_dice(table, story, DiceHandling.AI_ROLLS)
    dice = Dice(10)
    # No server roll can replace the player's pending die.
    assert "enter the result" in refused(table, story, dice=dice)
    done = advance(table, story, method="rolled", roll=3, dice=dice)
    assert done.roll == 3 and dice.asked == []
    assert events(table, story)[-1][3]["rolled_by"] == "player"


def test_several_levels_are_gained_one_at_a_time_until_one_needs_a_choice(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 6500))
    found = review(table, story)
    assert (found.reached_level, found.next_level_at) == (5, 300)
    advance(table, story)
    found = review(table, story)
    assert found.advancement_blockers == () and found.next_level_at == 900
    (offer,) = held(found.offers)
    # CRD Issue 15d M2 (P0-02): Fighter 3 is offered with its subclass pick.
    assert offer.class_level == 3 and offer.refusal is None
    assert offer.subclass_options == ("classes.fighter.champion",)
    assert "subclass" in refused(table, story, revision=2)
    assert reloaded(table, sheet)[0] == 2


def _fighter_rogue() -> Dnd5eCharacterState:
    """A level 1 Fighter / level 1 Rogue (Constitution +1): 11 + (5 + 1)."""
    base = fighter((LEVEL_1,), 11)  # a level 1 Fighter's counters
    return base.model_copy(
        update={
            "hit_point_gains": (LEVEL_1, FIXED),
            "hit_points": HitPoints(current=17, maximum=17, temporary=0),
            "classes": (
                ClassLevel(class_record_key=FIGHTER, level=1, hit_die=DieSize.D10),
                ClassLevel(class_record_key=ROGUE, level=1, hit_die=DieSize.D8),
            ),
            "level_history": (FIGHTER, ROGUE),
            "hit_point_dice": (
                HitPointDicePool(die=DieSize.D10, total=1, expended=0),
                HitPointDicePool(die=DieSize.D8, total=1, expended=0),
            ),
            "experience_points": 900,
        }
    )


def test_a_high_elf_reaching_character_level_3_gains_the_level(
    table: Table, srd_content: Seeder
) -> None:
    """CRD Issue 15d M2 (P0-02), the former over-refusal: a High Elf Fighter
    1 / Rogue 1 gaining Rogue 2 reaches character level 3, where Elven
    Lineage teaches Detect Magic with a free cast per Long Rest. That spell
    is fixed by the recorded lineage and the level, so both classes are
    offered, the gain is stored and survives reload, and the species is
    kept; casting it is M3 (its use is refused by name with all casting)."""
    old = _fighter_rogue()
    assert old.species == OriginSelection(record_key=ELF, choice_ids=("elf-lineage",))
    assert old.choices is not None and old.choices[0].selected[0] == VocabularyChoice(
        vocabulary="elven_lineage", value="high_elf"
    )
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.problems == () and found.advancement_blockers == ()
    assert [(o.class_record_key, o.refusal) for o in held(found.offers)] == [
        (FIGHTER, None),
        (ROGUE, None),
    ]
    advance(table, story, ROGUE)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.level_history == (FIGHTER, ROGUE, ROGUE)
    assert state.species == old.species and state.choices == old.choices
    # The exact grant is recovered from the reloaded sheet alone (lineage
    # choice + character level), with its use held by name.
    assert advancement.species_grants(old) == ()
    assert advancement.species_grants(state) == (
        (
            3,
            "Detect Magic (an Elven Lineage spell)",
            "it is a spell, and spellcasting is not supported yet (M3)",
        ),
    )
    fifth = state.model_copy(update={"level_history": (*state.level_history,) * 2})
    assert [g for _, g, _ in advancement.species_grants(fifth)] == [
        "Detect Magic (an Elven Lineage spell)",
        "Misty Step (an Elven Lineage spell)",
    ]


@pytest.mark.parametrize(
    ("lineage", "third", "fifth"),
    [
        ("drow", "Faerie Fire", "Darkness"),
        ("wood_elf", "Longstrider", "Pass without Trace"),
    ],
)
def test_each_elven_lineage_names_its_own_spells(
    lineage: str, third: str, fifth: str
) -> None:
    """Negative control on the lineage key: another recorded lineage names
    its own spells, never the High Elf's."""
    old = _fighter_rogue()
    assert old.choices is not None
    choice = old.choices[0].model_copy(
        update={
            "selected": (VocabularyChoice(vocabulary="elven_lineage", value=lineage),)
        }
    )
    state = old.model_copy(
        update={
            "choices": (choice, *old.choices[1:]),
            "level_history": (FIGHTER, ROGUE, ROGUE, ROGUE, ROGUE),
        }
    )
    assert [g for _, g, _ in advancement.species_grants(state)] == [
        f"{third} (an Elven Lineage spell)",
        f"{fifth} (an Elven Lineage spell)",
    ]


def test_a_level_in_either_class_of_a_multiclass_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """An Orc, whose species grants nothing at character level 3: the gain is
    legal and is kept."""
    story, sheet = in_story(table, srd_content, as_orc(_fighter_rogue()))
    found = review(table, story)
    assert found.problems == () and found.advancement_blockers == ()
    assert [
        (o.class_record_key, o.class_level, o.die, o.refusal)
        for o in held(found.offers)
    ] == [
        (FIGHTER, 2, "d10", None),
        (ROGUE, 2, "d8", None),
    ]
    # A Wizard's first level qualifies (Intelligence 15) but brings spells,
    # which this path cannot record: refused, not invented.
    assert "Level 1 in this class brings" in refused(table, story, "classes.wizard")
    assert "cantrips" in refused(table, story, "classes.wizard")
    advance(table, story, ROGUE)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.hit_points is not None
    assert state.level_history == (FIGHTER, ROGUE, ROGUE)
    assert [(c.class_record_key, c.level) for c in state.classes or ()] == [
        (FIGHTER, 1),
        (ROGUE, 2),
    ]
    assert state.hit_points.maximum == 23  # 17 + Rogue's fixed 5 + 1
    assert state.hit_point_dice == (
        HitPointDicePool(die=DieSize.D10, total=1, expended=0),
        HitPointDicePool(die=DieSize.D8, total=2, expended=0),
    )
    assert state.species == OriginSelection(record_key=ORC)
    # Level 3 (900 XP) was spent on the Rogue; the Fighter level waits for 2,700.
    assert "Level 4 needs 2700" in review(table, story).advancement_blockers[0]


HIT_DIE = {
    BARBARIAN: DieSize.D12,
    FIGHTER: DieSize.D10,
    "classes.monk": DieSize.D8,
    "classes.paladin": DieSize.D10,
    "classes.ranger": DieSize.D10,
    ROGUE: DieSize.D8,
}


def _at(class_key: str, level: int) -> Dnd5eCharacterState:
    """A complete single-class character at *level* with fixed gains, the
    first usage counter (if any) one use spent."""
    state = complete_character(
        real_index(), class_key, level, hit_die=HIT_DIE[class_key]
    )
    counters = state.usage_counters or ()
    if counters:
        counters = (counters[0].model_copy(update={"expended": 1}), *counters[1:])
    return state.model_copy(
        update={
            "hit_point_gains": (LEVEL_1, *(FIXED,) * (level - 1)),
            "usage_counters": counters or state.usage_counters,
            # The builder's Intelligence save is a Wizard's; a save would refuse it.
            "saving_throw_proficiencies": (),
        }
    )


@pytest.mark.parametrize(
    ("class_key", "level"),
    # Monk 1, a first level in a new class only, is the multiclass tests'.
    sorted(k for k in advancement.REVIEWED_LEVELS if k[1] > 1),
)
def test_every_admitted_cell_gains_a_valid_sheet(class_key: str, level: int) -> None:
    """Each admitted cell on the bound package, not only Fighter 2: the gained
    sheet validates, holds the class's counters at the new level (a spent use
    stays spent) and one more Hit Point Die, and a caster's single-class slot
    table at the new level (a spent slot stays spent); nothing else moves.
    The builders' Elf gains Elven Lineage spells at 3 and 5 (P0-02)."""
    index = real_index()
    before = _at(class_key, level - 1)
    # Rogue 3: the selected release types Thief's Jumper, so the hold is
    # lifted (its untyped negative: test_only_reviewed_class_levels_are_gained).
    assert advancement.gain_refusal(index, before, class_key) is None
    # A subclass and Barbarian 3's Primal Knowledge skill: the first offered.
    # (An unchosen Fighting Style is offered too, and left pending here.)
    found = advancement.level_choices(index, before, class_key)
    picks = advancement.LevelPicks()
    if found is not None and found.subclasses:
        primal = found.primal_options[:1]
        picks = advancement.LevelPicks(
            subclass=found.subclasses[0],
            primal_knowledge=(
                proficiency_legality.grant_key(primal[0]) if primal else None
            ),
        )
    slots_before = before.spell_slot_pools
    if slots_before:
        # One slot spent before the gain.
        first = slots_before[0]
        spent = first.levels[0].model_copy(update={"expended": 1})
        slots_before = (
            first.model_copy(update={"levels": (spent, *first.levels[1:])}),
            *slots_before[1:],
        )
        before = before.model_copy(update={"spell_slot_pools": slots_before})
    after = advancement.gained_state(index, before, class_key, FIXED, picks=picks)
    expected_slots = {
        r.slot_level: r.slots
        for r in index.slot_progression(class_key)
        if r.character_level == level
    }
    if slots_before:
        (pool,) = after.spell_slot_pools or ()
        assert {s.level: s.total for s in pool.levels} == expected_slots
        assert pool.levels[0].expended == 1
    else:
        assert not expected_slots and after.spell_slot_pools == slots_before
    assert [
        (c.class_record_key, c.level, c.subclass_record_key)
        for c in after.classes or ()
    ] == [(class_key, level, picks.subclass)]
    assert after.level_history == (class_key,) * level
    assert after.hit_point_dice == (
        HitPointDicePool(die=HIT_DIE[class_key], total=level, expended=0),
    )
    stated = {
        c.entitlement_key: c.maximum for c in counters_for(index, class_key, level)
    }
    held = after.usage_counters or ()
    assert {c.entitlement_key: c.maximum for c in held} == stated
    spent = (before.usage_counters or ())[:1]
    assert [
        c.expended for c in held if c.counter_id in {s.counter_id for s in spent}
    ] == [s.expended for s in spent]
    assert validation.validate_character(index, after) == ()
    moved = {"classes", "level_history", "hit_point_gains", "hit_point_dice"}
    moved |= {"usage_counters", "spell_slot_pools"}
    if picks.primal_knowledge is not None:
        moved |= {"skill_proficiencies"}
        assert (after.skill_proficiencies or ())[:-1] == before.skill_proficiencies
    assert after.model_dump(exclude=moved) == before.model_dump(exclude=moved)


def test_a_gained_level_brings_its_features_into_play_or_their_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What a gained feature does in play, read from the class level like
    any other holder. A Fighter who gains level 2 holds Tactical Mind: the
    selected release types it (C28), so the same ability check now executes
    it, with the Second Wind uses the level records to spend. On a binding
    that does not type it the guard still applies from the gained level: a
    typed refusal before any die. (Danger Sense: the test below.)"""
    index = real_index()
    before = _at(FIGHTER, 1)
    assert not tactical.gained(index, before)
    checks.prepare(check_proposal(), srd_character(before))
    after = advancement.gained_state(index, before, FIGHTER, FIXED)
    assert tactical.gained(index, after) and tactical.typed(index) is not None
    character = srd_character(after)
    operation = Operation(check_proposal().operation)
    assert operation in tactical.OFFERED and tactical.executed(operation, character)
    checks.prepare(check_proposal(), character)

    monkeypatch.setattr(tactical, "typed", lambda index: None)
    checks.prepare(check_proposal(), srd_character(before))
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(check_proposal(), srd_character(after))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "tactical_mind" in caught.value.detail


def test_a_barbarian_gaining_level_2_has_danger_sense_on_dexterity_saves() -> None:
    index = real_index()
    before = _at(BARBARIAN, 1)
    dex = saves.prepare(srd_character(before), AbilityScore.DEXTERITY, 12, "x")
    assert dex.advantage_sources == ()
    after = advancement.gained_state(index, before, BARBARIAN, FIXED)
    dex = saves.prepare(srd_character(after), AbilityScore.DEXTERITY, 12, "x")
    assert dex.advantage_sources == ("classes.barbarian.danger_sense/danger_sense",)


def test_refusals_write_nothing(table: Table, srd_content: Seeder) -> None:
    illegal = with_xp(fighter((LEVEL_1,), 12), 300)
    story, sheet = in_story(table, srd_content, illegal)
    assert "repair it first" in review(table, story).advancement_blockers[0]
    assert "repair it first" in refused(table, story)
    assert reloaded(table, sheet) == (1, illegal) and events(table, story) == []


def test_a_turn_in_progress_and_a_stale_revision_are_refused(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 300))
    with pytest.raises(StaleRevisionError):
        advance(table, story, revision=7)
    with table.factory() as s, s.begin():
        sequence = add_unresolved_sequence(s, story, sheet)
    with pytest.raises(AffectedEventsPendingError):
        advance(table, story)
    assert reloaded(table, sheet)[0] == 1
    with table.factory() as s, s.begin():
        complete_sequence(s, sequence)
    advance(table, story)
    assert reloaded(table, sheet)[0] == 2


# ---------------------------------------------------------------------------
# A first level in a new class (multiclassing, C15)
# ---------------------------------------------------------------------------

MONK = "classes.monk"


def scored(state: Dnd5eCharacterState, **scores: int) -> Dnd5eCharacterState:
    """*state* with these totals (the Sage's increase kept)."""
    return with_totals(state, **scores)


def restated(
    index: AuthorityIndex, record_key: str, kind: type[object], **changes: object
) -> AuthorityIndex:
    """*index* with *record_key*'s facts of *kind* changed, as a binding
    stating them otherwise would carry them."""
    record = index.records[record_key]
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(
                (
                    dataclasses.replace(f, fact=dataclasses.replace(f.fact, **changes))
                    if isinstance(f.fact, kind)
                    else f
                )
                for f in c.facts
            ),
        )
        for c in record.components
    )
    records = {
        **index.records,
        record_key: dataclasses.replace(record, components=components),
    }
    return dataclasses.replace(index, records=records)


def test_a_new_class_needs_the_bound_prerequisite_for_every_class() -> None:
    """character-creation.md "Multiclassing" > "Prerequisites", as C15 types
    it: the least score in the primary ability of the new class and of each
    current class, a printed "or" met by one and an "and" by all. A further
    level in a class already held has no prerequisite."""
    index = real_index()
    # The builders' Fighter: Strength 8, Dexterity 14, Wisdom 12.
    fighter_1 = as_orc(complete_character(index, FIGHTER, 1))
    # Monk is Dexterity and Wisdom: Wisdom 12 falls short.
    assert advancement.gain_refusal(index, fighter_1, MONK) == (
        "A first level in Monk needs a score of at least 13 in the primary "
        "ability of the new class and of each current class; this character "
        "falls short for Monk (Dexterity and Wisdom)."
    )
    # Wisdom 13: Monk met, and Fighter's "Strength or Dexterity" by Dexterity
    # alone (Strength 8).
    assert advancement.gain_refusal(index, scored(fighter_1, wisdom=13), MONK) is None
    # A current class short too: a Barbarian (Strength) with Strength 12.
    barbarian = scored(
        as_orc(complete_character(index, BARBARIAN, 1, hit_die=DieSize.D12)),
        strength=12,
        wisdom=13,
    )
    refusal = advancement.gain_refusal(index, barbarian, MONK)
    assert refusal is not None and refusal.endswith(
        "falls short for Barbarian (Strength)."
    )
    # Neither Fighter ability at 13: Fighter named with its printed "or".
    low = scored(fighter_1, dexterity=12, wisdom=13)
    refusal = advancement.gain_refusal(index, low, MONK)
    assert refusal is not None and refusal.endswith(
        "Monk (Dexterity and Wisdom), Fighter (Strength or Dexterity)."
    )
    # A further Fighter level has no prerequisite: Strength 8, Dexterity 8.
    weak = scored(fighter_1, dexterity=8)
    assert advancement.gain_refusal(index, weak, FIGHTER) is None
    # Read from the binding, not the code: a least score of 15, or Monk
    # printed as "Dexterity or Wisdom", changes the answer.
    harder = restated(
        index,
        advancement.MULTICLASSING,
        MulticlassPrerequisiteFact,
        minimum_score=15,
    )
    refusal = advancement.gain_refusal(harder, scored(fighter_1, wisdom=13), MONK)
    assert refusal is not None and "at least 15" in refusal
    either = restated(
        index,
        MONK,
        ClassPrimaryAbilityFact,
        any_of=(AbilityScore.DEXTERITY, AbilityScore.WISDOM),
        all_of=(),
    )
    assert advancement.gain_refusal(either, fighter_1, MONK) is None
    # Unstated, it is refused rather than assumed.
    unstated = dataclasses.replace(
        index,
        records={
            k: r for k, r in index.records.items() if k != advancement.MULTICLASSING
        },
    )
    refusal = advancement.gain_refusal(unstated, scored(fighter_1, wisdom=13), MONK)
    assert refusal is not None and "does not state" in refusal


def test_each_other_class_is_refused_for_its_own_reason() -> None:
    """With every score at 13, each class's first level is refused for its
    level 1 features, and also for its ``as_a_multiclass_character`` choice
    where it has one (Bard, Ranger, Rogue), both named, except Monk's, which
    grants only its Hit Point Die and brings neither a choice nor a recorded
    field, and Barbarian's, whose one choice (Weapon Mastery) is taken with
    the gain. Fixed multiclass grants are no longer a reason: a gain records
    them (``tests/pipeline/rpg/test_proficiency_legality.py``)."""
    index = real_index()
    thirteen = {a.value: 13 for a in AbilityScore}
    state = scored(as_orc(complete_character(index, FIGHTER, 1)), **thirteen)
    classes = sorted(k for k, r in index.records.items() if r.kind.value == "class")
    refusals = {
        k: advancement.gain_refusal(index, state, k) for k in classes if k != FIGHTER
    }
    assert [k for k, r in refusals.items() if r is None] == [BARBARIAN, MONK]
    rogue = refusals[ROGUE]
    assert rogue is not None
    assert (
        "A first level in Rogue grants a multiclass character 1 skill "
        "proficiency choice(s), which a level gain cannot take yet." in rogue
    )
    assert "expertise" in rogue and "weapon mastery" in rogue
    wizard = refusals["classes.wizard"]
    assert wizard is not None and "grants a multiclass" not in wizard
    assert "cantrips" in wizard
    # A Barbarian's Unarmored Defense and a Monk's: one at a time, a choice.
    barbarian_1 = scored(
        as_orc(complete_character(index, BARBARIAN, 1, hit_die=DieSize.D12)),
        **thirteen,
    )
    assert advancement.gain_refusal(index, barbarian_1, MONK) == (
        "A first level in Monk brings another way to calculate Armor Class "
        "beside unarmored defense; only one applies at a time, a choice this "
        "sheet cannot record yet."
    )
    # An override on the entry record the review rests on refuses.
    entry = f"{MONK}.as_a_multiclass_character"
    changed = dataclasses.replace(index, overridden=frozenset({entry}))
    refusal = advancement.gain_refusal(changed, state, MONK)
    assert refusal is not None and "override" in refusal
    # Not a class at all. The species grant at the character level reached
    # (the builders' Elf, Fighter 2, reaches 3: Elven Lineage) no longer
    # refuses (CRD Issue 15d M2, P0-02).
    assert advancement.gain_refusal(index, state, "animals.wolf") == (
        "That is not a class in this story's Rules Package."
    )
    elf = scored(complete_character(index, FIGHTER, 2), **thirteen)
    assert advancement.gain_refusal(index, elf, MONK) is None


def test_a_fighter_enters_monk_through_the_sheet_offer(
    table: Table, srd_content: Seeder
) -> None:
    """The legal entry, offered on the sheet and confirmed: Monk level 1 with
    the Hit Points for a level after the first (Monk's fixed 5, Constitution
    +1), a separate d8 pool, no proficiency or other grant, and nothing else
    moved. In play the sheet's recorded ordinary base stands (10 + Dexterity);
    Unarmored Defense (10 + Dexterity + Wisdom) applies only once recorded,
    and with no record the two differing bases refuse (Only One Base AC)."""
    old = scored(with_xp(fighter((LEVEL_1,), 11), 300), wisdom=13)
    story, sheet = in_story(table, srd_content, old)
    found = review(table, story)
    assert found.problems == () and found.advancement_blockers == ()
    offers = {o.class_record_key: o for o in found.offers}
    assert offers[FIGHTER].class_level == 2 and offers[FIGHTER].refusal is None
    monk = offers[MONK]
    assert (monk.class_level, monk.die, monk.fixed_allowed, monk.refusal) == (
        1,
        "d8",
        True,
        None,
    )
    assert [k for k, o in offers.items() if o.refusal is None] == [FIGHTER, MONK]
    dice = Dice(8)
    preview = advance(table, story, MONK, confirm=False, dice=dice)
    assert (preview.class_level, preview.maximum_to) == (1, 17)
    assert reloaded(table, sheet) == (1, old)
    advance(table, story, MONK, dice=dice)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and dice.asked == []
    assert state.classes == (
        ClassLevel(class_record_key=FIGHTER, level=1, hit_die=DieSize.D10),
        ClassLevel(class_record_key=MONK, level=1, hit_die=DieSize.D8),
    )
    assert state.level_history == (FIGHTER, MONK)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert state.hit_points is not None and state.hit_points.maximum == 17
    assert state.hit_point_dice == (
        HitPointDicePool(die=DieSize.D10, total=1, expended=0),
        HitPointDicePool(die=DieSize.D8, total=1, expended=0),
    )
    index = real_index()
    assert validation.validate_character(index, state) == ()
    assert validation.character_readiness(index, state) == ()
    # No starting proficiency, equipment, currency or counter was added.
    moved = {"classes", "level_history", "hit_point_gains", "hit_points"}
    moved |= {"hit_point_dice"}
    assert state.model_dump(exclude=moved) == old.model_dump(exclude=moved)
    ((kind, _, _, payload),) = events(table, story)
    assert (kind, payload["class_record_key"], payload["class_level"]) == (
        "advanced",
        MONK,
        1,
    )
    # In play (unarmored, no Shield; Dexterity 14, Wisdom 13): the recorded
    # ordinary base stands, unchanged by the entry.
    assert state.base_armor_class == old.base_armor_class
    unarmored = "classes.monk.unarmored_defense"
    before = defense.armor_class(srd_character(old))
    after = defense.armor_class(srd_character(state))
    assert (after.value, after.source, after.breakdown) == (
        before.value,
        before.source,
        before.breakdown,
    )
    assert (after.value, after.source) == (12, "play.d20_tests/base_ac")
    assert validation.base_armor_class_options(index, state) == (
        "default",
        "monk_unarmored_defense",
    )
    # Recorded, Unarmored Defense gives 10 + Dexterity 2 + Wisdom 1.
    chosen = state.model_copy(
        update={
            "base_armor_class": validation.base_armor_class_of("monk_unarmored_defense")
        }
    )
    ac = defense.armor_class(srd_character(chosen))
    assert (ac.value, ac.source) == (13, unarmored)
    assert ac.breakdown == {
        "unarmored_defense_base": 10,
        "dexterity_modifier": 2,
        "wisdom_modifier": 1,
    }
    # Unrecorded, the differing bases are never chosen for the bearer.
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(
            srd_character(state.model_copy(update={"base_armor_class": None}))
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert unarmored in caught.value.detail
    assert "base_armor_class" in caught.value.detail


def test_monks_entry_record_states_only_the_two_reviewed_facts() -> None:
    """What the review rests on: Monk's ``as_a_multiclass_character`` holds
    exactly the grant (all empty) and the skill choice (count 0), with no
    option, so no grant of it is omitted."""
    record = real_index().record(f"{MONK}.as_a_multiclass_character")
    assert record is not None
    (component,) = record.components
    assert component.options == ()
    assert [type(f.fact).__name__ for f in component.facts] == [
        "MulticlassProficiencyGrantFact",
        "MulticlassSkillProficiencyChoiceFact",
    ]
    grant, skill = (f.fact for f in component.facts)
    assert repr(grant) == (
        "MulticlassProficiencyGrantFact(saving_throws=(), "
        "weapons=WeaponCategories(categories=()), "
        "armor_training=ArmorTraining(armor=(), shields=False), "
        "tool_choice=None, tool_grant=())"
    )
    assert getattr(skill, "count", None) == 0


@pytest.mark.parametrize("handling", list(DiceHandling))
def test_a_rolled_first_level_uses_the_new_classs_die(
    table: Table, srd_content: Seeder, handling: DiceHandling
) -> None:
    """A rolled Monk entry: the server rolls 1d8 only on confirmation, or
    the player's request is stored first for class level 1 at character
    level 2, a face above 8 is refused, and the result is used once."""
    old = scored(with_xp(fighter((LEVEL_1,), 11), 300), wisdom=13)
    story, sheet = in_story(table, srd_content, old)
    set_dice(table, story, handling)
    dice = Dice(7)
    if handling is DiceHandling.AI_ROLLS:
        done = advance(table, story, MONK, "rolled", dice=dice)
        assert dice.asked == ["1d8"] and (done.roll, done.maximum_to) == (7, 19)
    else:
        advance(table, story, MONK, "rolled", dice=dice)
        assert review(table, story).die_request == rpg_sheet.DieRequest(
            class_record_key=MONK,
            class_level=1,
            level=2,
            die="d8",
            event_id=pending_id(table, story),
        )
        assert reloaded(table, sheet) == (1, old)
        assert "1 to 8" in refused(table, story, MONK, "rolled", roll=9)
        done = advance(table, story, MONK, "rolled", roll=7, dice=dice)
        assert dice.asked == [] and (done.roll, done.maximum_to) == (7, 19)
        with pytest.raises(StaleRevisionError):
            advance(table, story, MONK, "rolled", roll=7)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.level_history == (FIGHTER, MONK)
    assert state.hit_point_gains == (LEVEL_1, HitPointGain(method="rolled", roll=7))
    assert state.hit_points is not None and state.hit_points.maximum == 19


def test_an_ineligible_new_class_leaves_the_sheet_intact(
    table: Table, srd_content: Seeder
) -> None:
    """Wisdom 12: the Monk offer carries the prerequisite's sentence, and
    confirming it (fixed or rolled, under either dice mode) writes, rolls
    and requests nothing."""
    old = with_xp(fighter((LEVEL_1,), 11), 300)
    story, sheet = in_story(table, srd_content, old)
    reason = next(
        o.refusal for o in review(table, story).offers if o.class_record_key == MONK
    )
    assert reason is not None and "falls short for Monk" in reason
    dice = Dice(8)
    for handling in DiceHandling:
        set_dice(table, story, handling)
        for method in ("fixed", "rolled"):
            assert refused(table, story, MONK, method, dice=dice) == reason
    assert "not a class" in refused(table, story, "animals.wolf")
    assert dice.asked == [] and events(table, story) == []
    assert reloaded(table, sheet) == (1, old)


# ---------------------------------------------------------------------------
# A first level in Barbarian: Weapon Mastery chosen with the gain
# ---------------------------------------------------------------------------

WEAPONS = "equipment.weapons."
GREATAXE, HANDAXE = f"{WEAPONS}greataxe", f"{WEAPONS}handaxe"
PICKS = (GREATAXE, HANDAXE)
#: ``equipment.md`` Weapons table, transcribed by hand: the Simple Melee and
#: Martial Melee rows, the kinds "Simple or Martial Melee weapons" admits
#: (``classes.md`` Barbarian "Level 1: Weapon Mastery").
SIMPLE_MELEE = ["club", "dagger", "greatclub", "handaxe", "javelin"]
SIMPLE_MELEE += ["light_hammer", "mace", "quarterstaff", "sickle", "spear"]
MARTIAL_MELEE = ["battleaxe", "flail", "glaive", "greataxe", "greatsword"]
MARTIAL_MELEE += ["halberd", "lance", "longsword", "maul", "morningstar", "pike"]
MARTIAL_MELEE += ["rapier", "scimitar", "shortsword", "trident", "warhammer"]
MARTIAL_MELEE += ["war_pick", "whip"]
SRD_MELEE = tuple(sorted(WEAPONS + n for n in SIMPLE_MELEE + MARTIAL_MELEE))
ENTRY = f"{BARBARIAN}.as_a_multiclass_character"
MASTERY = f"{BARBARIAN}.weapon_mastery"


def _orc_rogue() -> Dnd5eCharacterState:
    """An Orc Rogue 1 (Strength 13 and Dexterity 14: Barbarian's and
    Rogue's primary abilities met; Constitution 13, so +1) with the cohort
    its sources state, 300 Experience Points and 9 Hit Points (8 + 1)."""
    index = real_index()
    base = as_orc(complete_character(index, ROGUE, 1, hit_die=DieSize.D8))
    return with_legal_grants(index, scored(base, strength=13)).model_copy(
        update={
            "experience_points": 300,
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(current=9, maximum=9, temporary=0),
        }
    )


def _entered(table: Table, srd_content: Seeder) -> tuple[UUID, UUID]:
    return in_story(table, srd_content, _orc_rogue())


def test_barbarians_first_level_offers_its_weapon_mastery_from_the_binding() -> None:
    """The offer is read from the bound package, not written here: two kinds
    (the Weapon Mastery column and the feature's own count agree), from
    exactly the Simple and Martial Melee weapons of the SRD table. Ranged
    kinds are excluded by each weapon's own Melee or Ranged group."""
    index = real_index()
    choice = advancement.mastery_choice(index, _orc_rogue(), BARBARIAN)
    assert choice is not None
    assert (choice.source, choice.count, choice.kinds) == (
        GrantSource(record_key=MASTERY, component_key="weapon_mastery"),
        2,
        SRD_MELEE,
    )
    # A further level in a class held, and a class level with no Weapon
    # Mastery growth, take none.
    assert advancement.mastery_choice(index, _orc_rogue(), ROGUE) is None
    assert advancement.mastery_refusal(None, PICKS) == (
        "This level takes no Weapon Mastery choice."
    )


@pytest.mark.parametrize(
    ("picks", "reason"),
    [
        ((), "Choose 2 different kinds"),
        ((GREATAXE,), "Choose 2 different kinds"),
        ((GREATAXE, GREATAXE), "Choose 2 different kinds"),
        ((GREATAXE, HANDAXE, f"{WEAPONS}club"), "Choose 2 different kinds"),
        ((GREATAXE, f"{WEAPONS}longbow"), "cannot take longbow"),
        ((GREATAXE, f"{WEAPONS}dart"), "cannot take dart"),
        ((GREATAXE, "equipment.armor.chain_mail"), "cannot take chain mail"),
        ((GREATAXE, f"{WEAPONS}no_such_axe"), "cannot take no such axe"),
    ],
    ids=[
        "none",
        "one",
        "twice",
        "three",
        "ranged",
        "simple-ranged",
        "armor",
        "unknown",
    ],
)
def test_an_invalid_weapon_mastery_selection_writes_nothing(
    table: Table, srd_content: Seeder, picks: tuple[str, ...], reason: str
) -> None:
    """Refused before any die, in preview and on confirmation, under either
    dice mode and method: no revision, event, request or roll."""
    story, sheet = _entered(table, srd_content)
    old = reloaded(table, sheet)
    dice = Dice(6)
    for handling in DiceHandling:
        set_dice(table, story, handling)
        for method in ("fixed", "rolled"):
            for confirm in (False, True):
                assert reason in refused(
                    table,
                    story,
                    BARBARIAN,
                    method,
                    confirm=confirm,
                    dice=dice,
                    weapon_mastery=picks,
                )
    # A level that takes no choice refuses one sent with it.
    assert "takes no Weapon Mastery" in refused(
        table, story, ROGUE, weapon_mastery=PICKS
    )
    assert dice.asked == [] and events(table, story) == []
    assert reloaded(table, sheet) == old
    assert review(table, story).die_request is None


def test_an_orc_rogue_enters_barbarian_with_two_melee_masteries(
    table: Table, srd_content: Seeder
) -> None:
    """The normal player path, read, previewed, confirmed and reloaded:
    Barbarian 1 with the Hit Points for a level after the first (Barbarian's
    fixed 7, Constitution +1), a separate d12 pool, two Rages, Martial
    weapons and Shields from the multiclass traits only (not Simple weapons,
    Light or Medium armor, its saves or skills), and the two kinds chosen,
    recorded under the feature's component so play reads them. Nothing else
    moves; the gained sheet validates whole; a retried confirmation is stale
    and nothing is applied twice."""
    story, sheet = _entered(table, srd_content)
    old = reloaded(table, sheet)[1]
    found = review(table, story)
    assert found.problems == () and found.grant_problems == ()
    assert found.advancement_blockers == ()
    offers = {o.class_record_key: o for o in found.offers}
    assert [k for k, o in offers.items() if o.refusal is None] == [ROGUE, BARBARIAN]
    barbarian = offers[BARBARIAN]
    assert (barbarian.class_level, barbarian.die, barbarian.fixed_allowed) == (
        1,
        "d12",
        True,
    )
    assert barbarian.weapon_mastery_count == 2
    assert barbarian.weapon_mastery_options == SRD_MELEE
    assert offers[ROGUE].weapon_mastery_count is None
    dice = Dice(12)
    preview = advance(table, story, BARBARIAN, confirm=False, weapon_mastery=PICKS)
    assert (preview.class_level, preview.maximum_to, preview.weapon_mastery) == (
        1,
        17,
        PICKS,
    )
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []
    advance(table, story, BARBARIAN, dice=dice, weapon_mastery=PICKS)
    revision, state = reloaded(table, sheet)
    assert revision == 2 and dice.asked == []
    assert state.classes == (
        ClassLevel(class_record_key=ROGUE, level=1, hit_die=DieSize.D8),
        ClassLevel(class_record_key=BARBARIAN, level=1, hit_die=DieSize.D12),
    )
    assert state.level_history == (ROGUE, BARBARIAN)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert state.hit_points == HitPoints(current=9, maximum=17, temporary=0)
    assert state.hit_point_dice == (
        HitPointDicePool(die=DieSize.D8, total=1, expended=0),
        HitPointDicePool(die=DieSize.D12, total=1, expended=0),
    )
    assert state.usage_counters == (
        *(old.usage_counters or ()),
        UsageCounter(
            counter_id=f"{BARBARIAN}:rages",
            source=GrantSource(record_key=BARBARIAN),
            entitlement_key="rages",
            maximum=2,
            expended=0,
        ),
    )
    entry = GrantSource(record_key=ENTRY, component_key="as_a_multiclass_character")
    assert state.weapon_proficiencies == (
        *(old.weapon_proficiencies or ()),
        WeaponProficiencyGrant(category=WeaponCategory.MARTIAL, source=entry),
    )
    assert state.armor_training == (
        *(old.armor_training or ()),
        ArmorTrainingGrant(category=ArmorCategory.SHIELD, source=entry),
    )
    index = real_index()
    schema = advancement.mastery_choice(index, old, BARBARIAN)
    assert schema is not None
    assert state.choices == (
        *(old.choices or ()),
        ChoiceRecord(
            choice_id=f"{BARBARIAN}:weapon_mastery",
            source=GrantSource(record_key=MASTERY, component_key="weapon_mastery"),
            schema_id=schema.schema_id,
            selected=(
                RecordChoice(record_key=GREATAXE),
                RecordChoice(record_key=HANDAXE),
            ),
        ),
    )
    moved = {"classes", "level_history", "hit_point_gains", "hit_points"}
    moved |= {"hit_point_dice", "usage_counters", "weapon_proficiencies"}
    moved |= {"armor_training", "choices"}
    assert state.model_dump(exclude=moved) == old.model_dump(exclude=moved)
    assert validation.validate_character(index, state) == ()
    assert validation.character_readiness(index, state) == ()
    assert proficiency_legality.grant_failures(index, state) == ()
    after = review(table, story)
    assert after.problems == () and after.grant_problems == ()
    ((kind, _, _, payload),) = events(table, story)
    assert (kind, payload["class_record_key"], payload["class_level"]) == (
        "advanced",
        BARBARIAN,
        1,
    )
    assert len(payload["after"]["choices"]) == len(payload["before"]["choices"]) + 1
    # Retried: stale, and nothing doubled.
    with pytest.raises(StaleRevisionError):
        advance(table, story, BARBARIAN, dice=dice, weapon_mastery=PICKS)
    assert reloaded(table, sheet) == (2, state) and len(events(table, story)) == 1
    # In play the chosen kinds' masteries are the character's; others are not.
    assert grants.weapon_mastery(index, state, HANDAXE, None) is True
    assert grants.weapon_mastery(index, state, f"{WEAPONS}longsword", None) is False


def test_a_player_rolled_entry_keeps_its_masteries_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """``player_rolls``: the kinds are stored with the d12 request; another
    selection is refused while it is open; the result alone gains the level
    with the request's kinds."""
    story, sheet = _entered(table, srd_content)
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    advance(table, story, BARBARIAN, "rolled", weapon_mastery=PICKS)
    request = review(table, story).die_request
    assert request == rpg_sheet.DieRequest(
        class_record_key=BARBARIAN,
        class_level=1,
        level=2,
        die="d12",
        event_id=pending_id(table, story),
        weapon_mastery=PICKS,
    )
    assert reloaded(table, sheet)[0] == 1
    other = (GREATAXE, f"{WEAPONS}maul")
    assert "cannot be changed now" in refused(
        table, story, BARBARIAN, "rolled", roll=5, weapon_mastery=other
    )
    done = advance(table, story, BARBARIAN, "rolled", roll=5)
    assert (done.roll, done.maximum_to, done.weapon_mastery) == (5, 15, PICKS)
    state = reloaded(table, sheet)[1]
    assert state.choices is not None
    assert [s.record_key for s in state.choices[-1].selected] == list(PICKS)  # type: ignore[union-attr]


def _without_range(index: AuthorityIndex, weapon: str) -> AuthorityIndex:
    record = index.records[weapon]
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(
                f for f in c.facts if not isinstance(f.fact, WeaponRangeClassFact)
            ),
        )
        for c in record.components
    )
    records = {
        **index.records,
        weapon: dataclasses.replace(record, components=components),
    }
    return dataclasses.replace(index, records=records)


def test_barbarians_entry_keeps_every_other_gate() -> None:
    """The prerequisite (Strength 13, and each current class's), the species
    grant at the character level reached, a second Armor Class calculation,
    an override on a record the review rests on, and a Weapon Mastery rule
    this path cannot execute each still refuse Barbarian 1, by name."""
    index = real_index()
    rogue = _orc_rogue()
    assert advancement.gain_refusal(index, rogue, BARBARIAN) is None
    weak = advancement.gain_refusal(index, scored(rogue, strength=12), BARBARIAN)
    assert weak is not None and weak.endswith("falls short for Barbarian (Strength).")
    clumsy = advancement.gain_refusal(index, scored(rogue, dexterity=12), BARBARIAN)
    assert clumsy is not None and clumsy.endswith("falls short for Rogue (Dexterity).")
    # A High Elf Rogue 2 reaches character level 3: Elven Lineage's spell is
    # admitted with the gain, not a gate (CRD Issue 15d M2, P0-02).
    elf = scored(complete_character(index, ROGUE, 2, hit_die=DieSize.D8), strength=13)
    assert advancement.gain_refusal(index, elf, BARBARIAN) is None
    # A Monk's Unarmored Defense beside Barbarian's: one at a time, a choice.
    monk = scored(
        as_orc(complete_character(index, MONK, 1, hit_die=DieSize.D8)),
        strength=13,
        wisdom=13,
    )
    assert advancement.gain_refusal(index, monk, BARBARIAN) == (
        "A first level in Barbarian brings another way to calculate Armor Class "
        "beside unarmored defense; only one applies at a time, a choice this "
        "sheet cannot record yet."
    )
    for touched in (MASTERY, ENTRY, f"{BARBARIAN}.rage"):
        changed = dataclasses.replace(index, overridden=frozenset({touched}))
        refusal = advancement.gain_refusal(changed, rogue, BARBARIAN)
        assert refusal is not None and "override" in refusal, touched
        assert advancement.mastery_choice(changed, rogue, BARBARIAN) is None
    # The rule's own count must agree with the table's; a restriction this
    # path cannot check refuses rather than offering unchecked kinds.
    three = restated(
        index,
        MASTERY,
        WeaponMasteryChoiceFact,
        count_by_level=(LevelCount(level=1, count=3),),
    )
    refusal = advancement.gain_refusal(three, rogue, BARBARIAN)
    assert refusal is not None and "states 3 kinds" in refusal
    proficient = restated(
        index, MASTERY, WeaponMasteryChoiceFact, requires_weapon_proficiency=True
    )
    refusal = advancement.gain_refusal(proficient, rogue, BARBARIAN)
    assert refusal is not None and "cannot check yet" in refusal
    unranged = _without_range(index, GREATAXE)
    refusal = advancement.gain_refusal(unranged, rogue, BARBARIAN)
    assert refusal is not None and "greataxe states no single Melee" in refusal


def test_entry_keeps_a_recorded_rogue_mastery_choice() -> None:
    """A Rogue's own Weapon Mastery choice on the sheet does not block the
    entry: it is kept as recorded, the Barbarian choice is added beside it,
    and the gained sheet adds no validation failure. The recorded choice
    replaces the legal builder's own Rogue choice (one record per source)."""
    index = real_index()
    rogue_choice = choice(
        index,
        "rogue-wm",
        f"{ROGUE}.weapon_mastery",
        "weapon_mastery",
        RecordChoice(record_key=f"{WEAPONS}dagger"),
        RecordChoice(record_key=f"{WEAPONS}shortbow"),
    )
    base = _orc_rogue()
    at = rogue_choice.source.record_key
    kept = tuple(c for c in base.choices or () if c.source.record_key != at)
    before = base.model_copy(update={"choices": (*kept, rogue_choice)})
    assert [c.source.record_key for c in before.choices or ()].count(at) == 1
    assert advancement.gain_refusal(index, before, BARBARIAN) is None
    after = advancement.gained_state(index, before, BARBARIAN, FIXED, PICKS)
    assert after.choices is not None and after.choices[:-1] == before.choices
    assert after.choices[-1].source.record_key == MASTERY
    assert set(validation.validate_character(index, after)) <= set(
        validation.validate_character(index, before)
    )


def test_melee_only_is_executed_in_play_from_each_weapons_group() -> None:
    """``grants.weapon_mastery`` reads the Barbarian rule's Melee restriction
    from the chosen kinds' own Melee or Ranged group: a recorded Melee kind
    is used, a Ranged one is an invalid selection, and a kind whose group the
    binding does not state refuses as missing authority."""
    index = real_index()
    entered = advancement.gained_state(index, _orc_rogue(), BARBARIAN, FIXED, PICKS)
    assert grants.weapon_mastery(index, entered, GREATAXE, None) is True
    assert entered.choices is not None
    *rest, chosen = entered.choices
    ranged = chosen.model_copy(
        update={"selected": (RecordChoice(record_key=f"{WEAPONS}longbow"),)}
    )
    bow = entered.model_copy(update={"choices": (*rest, ranged)})
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.weapon_mastery(index, bow, f"{WEAPONS}longbow", None)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "not a Melee weapon" in caught.value.detail
    with pytest.raises(AdjudicationRefusal) as caught:
        grants.weapon_mastery(_without_range(index, GREATAXE), entered, GREATAXE, None)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_a_weapon_both_classes_train_adds_the_proficiency_bonus_once() -> None:
    """A weapon two sources train is recorded once per source (Owner
    Decision A) and read as one proficiency. The Orc Rogue's Rapier grant
    and Barbarian's Martial weapons both cover a Rapier: the reader answers
    a boolean. (A Rogue's attack is refused in play before any roll by the
    Sneak Attack guard, so the attack is shown on a Fighter, whose Martial
    weapons Barbarian's entry grants again: the character level 2
    Proficiency Bonus, +2, is added once beside Strength.)"""
    from tests.pipeline.rpg.test_weapon_attacks import (
        _creature,
        _dice,
        _proposal,
        _run,
    )
    from tests.rpg_characters import item

    index = real_index()
    rapier, longsword = f"{WEAPONS}rapier", f"{WEAPONS}longsword"
    rogue = advancement.gained_state(index, _orc_rogue(), BARBARIAN, FIXED, PICKS)
    sources = sorted(
        g.source.record_key
        for g in rogue.weapon_proficiencies or ()
        if g.weapon_record_key == rapier or g.category is WeaponCategory.MARTIAL
    )
    assert sources == [ENTRY, ROGUE]
    properties = frozenset(
        f.fact.weapon_property
        for c in index.records[rapier].components
        for f in c.facts
        if isinstance(f.fact, WeaponPropertyFact)
    )
    assert (
        grants.weapon_proficiency(
            index, rogue, rapier, WeaponCategory.MARTIAL, properties
        )
        is True
    )
    fighter_1 = scored(fighter((LEVEL_1,), 11), strength=13)
    assert advancement.gain_refusal(index, fighter_1, BARBARIAN) is None
    entered = advancement.gained_state(index, fighter_1, BARBARIAN, FIXED, PICKS)
    martial = [
        g.source.record_key
        for g in entered.weapon_proficiencies or ()
        if g.category is WeaponCategory.MARTIAL
    ]
    assert sorted(martial) == [ENTRY, FIGHTER]
    wielded = dataclasses.replace(item(longsword), equipped=True)
    wolf = _creature()
    record = _run(
        srd_character(entered, items=(wielded,)),
        wolf,
        _proposal(wolf, wielded),
        _dice((10,), (3,)),
    )
    breakdown = json.loads(record.modifiers_json)["breakdown"]
    assert breakdown == {"strength_modifier": 1, "proficiency_bonus": 2}
    assert record.total == 13


def test_barbarians_first_level_is_gained_over_http(
    table: Table, srd_content: Seeder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real routes: the offer carries the count and options; a wrong
    selection is a ``422`` that writes nothing; the confirmed selection is
    gained and shown; the retry is a ``409``."""
    from fastapi.testclient import TestClient

    from afterworlds.api.app import create_app
    from afterworlds.api.config import ApiSettings
    from afterworlds.api.rpg_sheet import RpgSheet

    story, sheet = _entered(table, srd_content)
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
        "class_record_key": BARBARIAN,
        "method": "fixed",
        "confirm": True,
    }
    with TestClient(app) as client:
        app.state.rpg_sheet = RpgSheet(table.factory, Dice(6))
        (offer,) = [
            o
            for o in client.get(url).json()["offers"]
            if o["class_record_key"] == BARBARIAN
        ]
        assert (offer["weapon_mastery_count"], offer["refusal"]) == (2, None)
        assert offer["weapon_mastery_options"] == list(SRD_MELEE)
        bad = client.post(
            f"{url}/advance",
            json={**body, "weapon_mastery": [GREATAXE, f"{WEAPONS}longbow"]},
        )
        assert bad.status_code == 422 and "longbow" in bad.json()["detail"]["problems"]
        assert reloaded(table, sheet)[0] == 1 and events(table, story) == []
        resp = client.post(f"{url}/advance", json={**body, "weapon_mastery": PICKS})
        assert resp.status_code == 200
        view = resp.json()
        assert (view["level"], view["maximum_hp"], view["sheet_revision"]) == (2, 17, 2)
        assert view["level_gain"]["weapon_mastery"] == list(PICKS)
        retried = client.post(f"{url}/advance", json={**body, "weapon_mastery": PICKS})
        assert retried.status_code == 409
    revision, state = reloaded(table, sheet)
    assert revision == 2 and state.level_history == (ROGUE, BARBARIAN)


# ---------------------------------------------------------------------------
# The GameMaster's award
# ---------------------------------------------------------------------------


def test_an_award_adds_to_the_total_once_per_turn(
    table: Table, srd_content: Seeder
) -> None:
    old = fighter((LEVEL_1,), 11)
    story, sheet = in_story(table, srd_content, old)
    award(table, story, 300)
    revision, state = reloaded(table, sheet)
    assert (revision, state.experience_points) == (2, 300)
    assert state.model_dump(exclude={"experience_points"}) == old.model_dump(
        exclude={"experience_points"}
    )
    assert events(table, story) == [
        (
            "awarded",
            1,
            str(TURN),
            {
                "amount": 300,
                "reason": "Drove off the ghouls",
                "decided": "gamemaster",
                "basis": "challenge",
                "experience_points_before": 0,
                "experience_points_after": 300,
            },
        )
    ]
    # The same Turn cannot award twice, even at the current revision.
    with pytest.raises(StaleRevisionError):
        award(table, story, 300, revision=2)
    for amount in (0, -5):
        with pytest.raises(InvalidStateError) as caught:
            award(table, story, amount, revision=2, turn=UUID(int=amount + 10))
        assert caught.value.failures[0].code is FailureCode.INCONSISTENT
    with pytest.raises(StaleRevisionError):
        award(table, story, 50, revision=1, turn=UUID(int=99))
    assert reloaded(table, sheet)[1].experience_points == 300
    assert len(events(table, story)) == 1
    # The award makes a level available; only the player's request gains it.
    assert review(table, story).advancement_blockers == ()
    assert reloaded(table, sheet)[1].level_history == (FIGHTER,)


def test_current_hit_points_are_kept_apart_from_the_maximum(
    table: Table, srd_content: Seeder
) -> None:
    wounded = with_xp(fighter((LEVEL_1,), 11), 300).model_copy(
        update={"hit_points": HitPoints(current=3, maximum=11, temporary=4)}
    )
    story, sheet = in_story(table, srd_content, wounded)
    advance(table, story)
    hit_points = reloaded(table, sheet)[1].hit_points
    assert hit_points == HitPoints(current=3, maximum=18, temporary=4)


# ---------------------------------------------------------------------------
# Over HTTP: the real routes, with the sheet seam on this store
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("dice_handling", list(DiceHandling))
def test_a_level_is_gained_over_http(
    table: Table,
    srd_content: Seeder,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dice_handling: DiceHandling,
) -> None:
    """``GET`` the sheet, preview, confirm (and under ``player_rolls`` submit
    the result against the stored request); the retried confirmation is a
    ``409`` and changes nothing."""
    from fastapi.testclient import TestClient

    from afterworlds.api.app import create_app
    from afterworlds.api.config import ApiSettings
    from afterworlds.api.rpg_sheet import RpgSheet

    story, sheet = in_story(table, srd_content, with_xp(fighter((LEVEL_1,), 11), 300))
    set_dice(table, story, dice_handling)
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
        "method": "rolled",
        "confirm": False,
    }
    with TestClient(app) as client:
        app.state.rpg_sheet = RpgSheet(table.factory, Dice(6))
        (offer,) = [o for o in client.get(url).json()["offers"] if o["class_level"] > 1]
        player = dice_handling is DiceHandling.PLAYER_ROLLS
        assert offer["rolled_by"] == ("player" if player else "server")
        preview = client.post(f"{url}/advance", json=body).json()["level_gain"]
        assert (preview["roll"], preview["maximum_to"]) == (None, None)
        confirm = {**body, "confirm": True}
        resp = client.post(f"{url}/advance", json=confirm)
        assert resp.status_code == 200
        if player:
            view = resp.json()
            assert view["sheet_revision"] == 1 and view["die_request"]["die"] == "d10"
            # The stored event's id goes out, and a repeated request keeps it.
            opened = view["die_request"]["event_id"]
            assert opened == pending_id(table, story)
            again = client.post(f"{url}/advance", json=confirm).json()
            assert again["die_request"]["event_id"] == opened
            resp = client.post(f"{url}/advance", json={**confirm, "roll": 6})
            assert resp.status_code == 200
        view = resp.json()
        assert (view["level"], view["maximum_hp"], view["sheet_revision"]) == (
            2,
            18,
            2,
        )
        assert view["level_gain"]["roll"] == 6 and view["die_request"] is None
        retried = client.post(f"{url}/advance", json={**confirm, "roll": 6})
        assert retried.status_code == 409
    assert reloaded(table, sheet)[0] == 2
    assert [e[0] for e in events(table, story)][-1] == "advanced"
