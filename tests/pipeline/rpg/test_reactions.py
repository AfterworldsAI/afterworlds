"""Opportunity Attack triggers on a move (issue #211 M2b, ADR-015b 15b-42).

The mill yard: a goblin warrior at G8 and the hero passing by it. Code
checks every trigger before the GameMaster is offered the attack.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper import fixture
from afterworlds.mapper.models import Snapshot, Square, Token
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    DeathState,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.reactions import (
    OpportunityTrigger,
    creature_tokens,
    opportunity_triggers,
    trigger_id,
)
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

GOBLIN_TEMPLATE = "monsters.goblins.goblin_warrior"
#: F8, beside the goblin at G8, then two squares west: the first step leaves
#: its 5-ft reach.
PAST = ((5, 7), (4, 7), (3, 7))


def _with(subject: Any, *kinds: ConditionKind) -> Any:
    instances = tuple(
        ConditionInstance(
            instance_id=f"c{i}",
            condition=kind,
            visibility=ConditionVisibility.VISIBLE,
        )
        for i, kind in enumerate(kinds)
    )
    state = subject.stored.state.model_copy(update={"conditions": instances})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


@dataclasses.dataclass
class _Yard:
    snap: Snapshot
    hero: TurnSubject
    goblin: TurnCreature
    document: TurnCoordination

    @property
    def goblin_ref(self) -> SubjectReference:
        return SubjectReference(kind="creature", subject_id=self.goblin.subject_id)

    def triggers(
        self,
        travelled: tuple[Square, ...] = PAST,
        *,
        disengage: bool = False,
        creatures: dict[str, TurnCreature] | None = None,
        hero: TurnSubject | None = None,
    ) -> tuple[OpportunityTrigger, ...]:
        return opportunity_triggers(
            self.snap,
            mover_token=fixture.HERO,
            mover=hero or self.hero,
            travelled=travelled,
            disengage=disengage,
            document=self.document,
            creatures=(
                creatures if creatures is not None else {fixture.GOBLIN: self.goblin}
            ),
        )


def _yard(*, encounter: bool = True, goblin: TurnCreature | None = None) -> _Yard:
    hero = _attacker()
    goblin = goblin or _creature(GOBLIN_TEMPLATE, hp=10)
    refs = fixture.FixtureRefs(
        hero_ref=f"character:{hero.subject_id}",
        goblin_ref=f"creature:{goblin.subject_id}",
    )
    snap = fixture.build(refs, with_hidden=False)
    document = TurnCoordination()
    if encounter:
        order = (
            InitiativeEntry(
                subject=SubjectReference(kind="character", subject_id=hero.subject_id),
                total=15,
            ),
            InitiativeEntry(
                subject=SubjectReference(kind="creature", subject_id=goblin.subject_id),
                total=9,
            ),
        )
        document, _ = coordination.start_encounter(
            document, order, encounter_id=uuid4()
        )
    return _Yard(snap, hero, goblin, document)


def test_leaving_the_goblin_s_reach_triggers_its_opportunity_attack() -> None:
    yard = _yard()
    [trigger] = yard.triggers()
    assert trigger.trigger_id == trigger_id(fixture.GOBLIN, 0, (5, 7))
    assert trigger.reactor == yard.goblin_ref
    assert (trigger.step, trigger.square, trigger.reach_ft) == (0, (5, 7), 5)
    # The Scimitar, its melee attack; never the Shortbow.
    assert trigger.entries == ("Scimitar",)
    assert trigger.ledger()["interruption_point"] == "F8"


def test_outside_an_encounter_nothing_triggers() -> None:
    assert _yard(encounter=False).triggers() == ()


def test_disengaging_or_staying_in_reach_triggers_nothing() -> None:
    yard = _yard()
    assert yard.triggers(disengage=True) == ()
    # F8 to F9 and G9: always within 5 ft of G8.
    assert yard.triggers(((5, 7), (5, 8), (6, 8))) == ()
    # Coming toward it is not leaving it.
    assert yard.triggers(((3, 7), (4, 7), (5, 7))) == ()


def test_a_spent_reaction_or_a_creature_outside_the_order_triggers_nothing() -> None:
    yard = _yard()
    spent, _ = coordination.take_reaction(yard.document, yard.goblin_ref)
    assert dataclasses.replace(yard, document=spent).triggers() == ()
    other = _yard()
    hero = SubjectReference(kind="character", subject_id=other.hero.subject_id)
    order = (InitiativeEntry(subject=hero, total=12),)
    alone, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    assert dataclasses.replace(other, document=alone).triggers() == ()


def test_an_ally_does_not_take_an_opportunity_attack() -> None:
    yard = _yard()
    tokens = tuple(
        t.model_copy(update={"side": "party"}) if t.token_id == fixture.GOBLIN else t
        for t in yard.snap.tokens
    )
    friendly = dataclasses.replace(
        yard, snap=yard.snap.model_copy(update={"tokens": tokens})
    )
    assert friendly.triggers() == ()


@pytest.mark.parametrize(
    "condition", [ConditionKind.BLINDED, ConditionKind.UNCONSCIOUS]
)
def test_a_blinded_or_incapacitated_goblin_takes_none(
    condition: ConditionKind,
) -> None:
    goblin = _with(_creature(GOBLIN_TEMPLATE, hp=10), condition)
    assert _yard(goblin=goblin).triggers() == ()


def test_an_invisible_mover_is_not_seen() -> None:
    yard = _yard()
    assert yard.triggers(hero=_with(yard.hero, ConditionKind.INVISIBLE)) == ()


def test_a_trigger_in_darkness_refuses_rather_than_guessing() -> None:
    yard = _yard()
    areas = tuple(
        a.model_copy(update={"indoors": True}) if a.area_id == "yard" else a
        for a in yard.snap.areas
    )
    dark = dataclasses.replace(yard, snap=yard.snap.model_copy(update={"areas": areas}))
    with pytest.raises(AdjudicationRefusal) as refused:
        dark.triggers()
    assert refused.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "F8" in str(refused.value)


def test_a_combatant_not_read_refuses() -> None:
    with pytest.raises(AdjudicationRefusal) as refused:
        _yard().triggers(creatures={})
    assert refused.value.kind is RefusalKind.MISSING_STATE


def test_triggers_come_in_route_order_then_initiative() -> None:
    yard = _yard()
    second = _creature(GOBLIN_TEMPLATE, hp=10)
    # A second goblin at C9, beside D8: the route leaves its reach at D8,
    # after it leaves the first goblin's at F8.
    token = Token(
        token_id="goblin-2",
        glyph="G",
        ref=f"creature:{second.subject_id}",
        side="hostile",
        square=(2, 8),
    )
    snap = yard.snap.model_copy(update={"tokens": (*yard.snap.tokens, token)})
    # The second goblin acts first in the order; the route still decides.
    order = (
        InitiativeEntry(
            subject=SubjectReference(kind="creature", subject_id=second.subject_id),
            total=20,
        ),
        *yard.document.encounter.order,  # type: ignore[union-attr]
    )
    document, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    both = dataclasses.replace(yard, snap=snap, document=document)
    route = ((5, 7), (4, 7), (3, 7), (2, 7), (1, 6))
    creatures = {fixture.GOBLIN: yard.goblin, "goblin-2": second}
    found = both.triggers(route, creatures=creatures)
    assert [(t.token_id, t.step) for t in found] == [
        (fixture.GOBLIN, 0),
        ("goblin-2", 3),
    ]


def test_creature_tokens_names_each_placed_creature() -> None:
    yard = _yard()
    assert creature_tokens(yard.snap) == {fixture.GOBLIN: yard.goblin_ref}


def test_a_dead_goblin_takes_none() -> None:
    """Codex review on #217: a monster's death sets its death state without
    Incapacitated, and a dead creature cannot attack."""
    goblin = _creature(GOBLIN_TEMPLATE, hp=10)
    dead = DeathState(successes=0, failures=0, stable=False, dead=True)
    state = goblin.stored.state.model_copy(update={"death_state": dead})
    goblin = dataclasses.replace(
        goblin, stored=dataclasses.replace(goblin.stored, state=state)
    )
    assert _yard(goblin=goblin).triggers() == ()


def test_the_mover_s_own_light_goes_with_it_to_the_interruption_point() -> None:
    """Codex review on #217: a torch the mover carries lights the area it is
    in when the attack happens, not the one the move started in."""
    yard = _yard()
    areas = tuple(
        a.model_copy(update={"indoors": True}) if a.area_id == "yard" else a
        for a in yard.snap.areas
    )
    # The hero starts in the mill (another dark indoor area) with a torch.
    tokens = tuple(
        (
            t.model_copy(update={"square": (9, 4), "carries_light": True})
            if t.token_id == fixture.HERO
            else t
        )
        for t in yard.snap.tokens
    )
    lit = yard.snap.model_copy(update={"areas": areas, "tokens": tokens})
    [trigger] = dataclasses.replace(yard, snap=lit).triggers()
    assert trigger.square == (5, 7)
    # Without the torch, the yard is dark at F8 and the trigger refuses.
    unlit = lit.model_copy(
        update={
            "tokens": tuple(
                t.model_copy(update={"carries_light": False}) for t in tokens
            )
        }
    )
    with pytest.raises(AdjudicationRefusal):
        dataclasses.replace(yard, snap=unlit).triggers()


def test_a_door_the_move_opened_on_the_way_no_longer_blocks_sight() -> None:
    """Codex review on #217: a Giant Ape at G5 (10-ft reach) sees the hero
    at I5, inside the mill, only through the mill door the move opened at
    H5. The hero's torch lights the mill."""
    from afterworlds.mapper.models import MarkExplored, RefineArea
    from afterworlds.mapper.updates import apply_all

    ape = _creature("animals.giant_ape", hp=100)
    yard = _yard(goblin=ape)
    mill = tuple((c, r) for c in range(8, 12) for r in range(10))
    snap = apply_all(
        yard.snap,
        [
            RefineArea(base_revision=0, area="mill"),
            MarkExplored(base_revision=0, squares=mill),
        ],
        current_revision=0,
        seed=1,
    )
    placed = {fixture.GOBLIN: {"square": (6, 4)}}
    placed[fixture.HERO] = {"square": (7, 4), "carries_light": True}
    tokens = tuple(
        t.model_copy(update=placed[t.token_id]) if t.token_id in placed else t
        for t in snap.tokens
    )
    scene = dataclasses.replace(yard, snap=snap.model_copy(update={"tokens": tokens}))

    def found(opened: tuple[tuple[int, str], ...]) -> tuple[OpportunityTrigger, ...]:
        return opportunity_triggers(
            scene.snap,
            mover_token=fixture.HERO,
            mover=scene.hero,
            travelled=((7, 4), (8, 4), (9, 4)),
            disengage=False,
            document=scene.document,
            creatures={fixture.GOBLIN: ape},
            opened=opened,
        )

    [trigger] = found(((0, fixture.MILL_DOOR),))
    assert (trigger.square, trigger.reach_ft, trigger.entries) == (
        (8, 4),
        10,
        ("Fist",),
    )
    # Closed, or opened only later on the route, the door hides the hero.
    assert found(()) == ()
    assert found(((2, fixture.MILL_DOOR),)) == ()


WYVERN = "monsters.wyvern.wyvern"


def test_each_attack_s_reach_triggers_where_the_move_leaves_it() -> None:
    """Codex review on #217: a Wyvern's Bite reaches 5 ft and its Sting 10
    ft. Leaving the Bite's reach at F8 triggers the Bite though the hero is
    still within the Sting's; leaving that at E8 triggers the Sting."""
    wyvern = _creature(WYVERN, hp=200)
    yard = _yard(goblin=wyvern)
    creatures = {fixture.GOBLIN: wyvern}
    bite, sting = yard.triggers(creatures=creatures)
    assert (bite.step, bite.square, bite.reach_ft, bite.entries) == (
        0,
        (5, 7),
        5,
        ("Bite",),
    )
    assert (sting.step, sting.square, sting.reach_ft, sting.entries) == (
        1,
        (4, 7),
        10,
        ("Sting",),
    )
    assert bite.trigger_id != sting.trigger_id
    # From 5 ft to 10 ft away: the Bite only, as the hero stays in Sting reach.
    [only] = yard.triggers(PAST[:2], creatures=creatures)
    assert only.entries == ("Bite",)


def test_leaving_a_reach_again_triggers_again() -> None:
    """Back into the goblin's reach and out again: a second trigger, for the
    GameMaster to decide if it declined the first."""
    yard = _yard()
    out_in_out = ((5, 7), (4, 7), (5, 7), (4, 8))
    first, again = yard.triggers(out_in_out)
    assert (first.square, again.square) == ((5, 7), (5, 7))
    assert (first.step, again.step) == (0, 2)
    assert first.trigger_id != again.trigger_id


def _large_hero(yard: _Yard) -> _Yard:
    """The hero's token as a 2-by-2 (Large) footprint."""
    tokens = tuple(
        t.model_copy(update={"footprint": 2}) if t.token_id == fixture.HERO else t
        for t in yard.snap.tokens
    )
    return dataclasses.replace(
        yard, snap=yard.snap.model_copy(update={"tokens": tokens})
    )


def test_a_larger_mover_s_reach_counts_every_square_it_fills() -> None:
    """Codex review on #217: a 2-by-2 mover anchored at E8 fills F8, beside
    the goblin at G8, though its anchor is 10 ft away. Stepping its anchor to
    D8 takes F8 beyond the goblin's 5-ft reach, which triggers."""
    yard = _large_hero(_yard())
    [trigger] = yard.triggers(((4, 7), (3, 7)))
    assert (trigger.step, trigger.square, trigger.reach_ft) == (0, (4, 7), 5)
    # Still beside it after the step (anchor F7 fills F8): nothing leaves.
    assert yard.triggers(((4, 7), (4, 6))) == ()


def test_a_familiar_takes_no_opportunity_attack() -> None:
    """Codex review on #217: "A familiar can't attack" (Find Familiar), so a
    familiar cat offers no Scratch to a move that leaves its reach; the same
    cat, not a familiar, does."""
    from tests.pipeline.rpg.test_familiar_limits import _familiar

    plain = _creature("animals.cat", hp=4)
    [trigger] = _yard(goblin=plain).triggers(creatures={fixture.GOBLIN: plain})
    assert trigger.entries == ("Scratch",)
    cat = _familiar(plain)
    assert _yard(goblin=cat).triggers(creatures={fixture.GOBLIN: cat}) == ()
