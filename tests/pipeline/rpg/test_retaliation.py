"""CRD Issue 15d (#231 Owner choice A): Berserker Retaliation, offered to the
player after qualifying creature damage (``classes.md``:365).

Every executing case reads the recorded, selected release (C24, which keeps
C23's facts here), checked to carry exactly the C23 Retaliation and Unarmed
Strike payloads of
``test_retaliation_and_reroll_facts``. The historical C22, pinned, types only
Retaliation's progression entry, so its damage stays held there.

Through the service (``prepare_turn`` then ``resolve_turn``): the player's
acceptance and decline, the choice of weapon, the not-triggered cases, the
refusals before any die, privacy, the save-effect route, a creature's later
attacks lapsing, and a paused sequence resuming on the same dice.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    DamageTriggeredAttackFact,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RetaliationJudgment,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import retaliation
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import PlayerInputRequired
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.ingestion.mechanical.test_retaliation_and_reroll_facts import (
    ONE_ATTACK,
    REACTION,
)
from tests.ingestion.mechanical.test_retaliation_and_reroll_facts import (
    RETALIATION as RETALIATION_PAYLOAD,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import _with_facts, selected_index
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _creature,
    _proposal,
    _wielded,
    hands_for,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.test_trait_legality import c22_index

BERSERKER = "classes.barbarian.path_of_the_berserker"
UNARMED = retaliation.UNARMED_STRIKE
HANDAXE = _wielded("equipment.weapons.handaxe")
TAKE, LET_GO = f"{retaliation.TAKE}:0", retaliation.LET_GO
TAKE_UNARMED = f"{retaliation.TAKE}:1"
#: The Club and the Unarmed Strike's typed ways (Damage, Shove push and
#: Prone, Grapple with the free hand), then letting it go.
ASKED = [*(f"{retaliation.TAKE}:{i}" for i in range(5)), LET_GO]
STORY = UUID("00000000-0000-0000-0000-00000000e7a1")


#: C23's amended Unarmed Strike facts (interface.md section 5), by component.
UNARMED_FACTS = {
    "definition": {"family": "attack_reach", "range_class": "melee", "reach_feet": 5},
    "effect_choice": {
        "family": "effect_option_choice",
        "options": ["damage_option", "grapple_option", "shove_option"],
    },
    "damage_option": {
        "family": "formula_attack",
        "attack_ability": "strength",
        "adds_proficiency_bonus": True,
        "damage_type": "bludgeoning",
        "damage_base": 1,
        "damage_ability": "strength",
    },
}


@lru_cache(maxsize=1)
def typed_index() -> AuthorityIndex:
    """The recorded, selected release (C24), unchanged, once its Retaliation
    and Unarmed Strike facts are checked to be exactly C23's."""
    base = selected_index()
    found = base.component(retaliation.RETALIATION, "retaliation")
    assert found is not None
    wanted = tuple(map(fact_from_payload, (REACTION, ONE_ATTACK, RETALIATION_PAYLOAD)))
    typed_facts = [f.fact for f in found.facts]
    assert all(w in typed_facts for w in wanted)
    assert len(typed_facts) == len(wanted) + 1  # and the progression entry
    for component, payload in UNARMED_FACTS.items():
        typed = base.component(UNARMED, component)
        assert typed is not None
        assert tuple(f.fact for f in typed.facts) == (fact_from_payload(payload),)
    return base


def untyped_unarmed_index() -> AuthorityIndex:
    """Negative fixture only: the selected C23 with the Unarmed Strike's three
    components stripped of their facts (a missing-fact mutation)."""
    return _with_facts({(UNARMED, c): () for c in UNARMED_FACTS}, typed_index())


def _berserker(
    index: AuthorityIndex | None = None,
    items: tuple[Any, ...] = (CLUB,),
    temporary: int = 0,
    level: int = 10,
    subclass: str | None = BERSERKER,
) -> TurnCharacter:
    index = index or typed_index()
    state = legal_character(index, "classes.barbarian", level, subclass=subclass)
    # The builder's d6 Hit Die leaves 7: enough to stand through a Multiattack.
    hp = state.hit_points
    assert hp is not None
    fresh = {"current": 60, "maximum": 60, "temporary": temporary}
    state = state.model_copy(update={"hit_points": hp.model_copy(update=fresh)})
    return srd_character(state, items=items, index=index)


def _ref(subject: TurnCharacter | TurnCreature) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]


def _encounter(
    hero: TurnCharacter, *creatures: TurnCreature, spent: bool = False
) -> TurnCoordination:
    """An encounter, the first creature's turn begun; the hero's Reaction
    *spent* or open."""
    order = tuple(
        InitiativeEntry(subject=_ref(c), total=20 - i) for i, c in enumerate(creatures)
    ) + (
        InitiativeEntry(subject=_ref(hero), total=1),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(
        doc, "begin", _ref(creatures[0]), begun_this_turn=False
    )
    if spent:
        doc, _ = coordination.take_reaction(doc, _ref(hero))
    return doc


def _service(
    document: TurnCoordination | None, *creatures: TurnCreature
) -> RpgAdjudicationPassService:
    by_id = {str(c.subject_id): c for c in creatures}
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: (
            None if document is None else StoredCoordination(STORY, 1, document)
        ),
        aura_loader=lambda _story: [],  # no aura holder in the story
    )


def _offer(
    hero: TurnCharacter,
    creature: TurnCreature,
    weapon: Any = CLUB,
    *,
    hidden_source: bool = False,
    unseen_by_source: bool = False,
    unarmed: str = "damage_option",
    shove_outcome: str | None = None,
    **facts: Any,
) -> RollProposal:
    """The Sojourner's Retaliation against *creature* with *weapon* (or, for
    ``None``, the Unarmed Strike's *unarmed* option: Damage by default)."""
    proposal = _proposal(creature, weapon or CLUB, **facts)
    sel = proposal.weapon_attack
    assert sel is not None
    if weapon is None:
        update: dict[str, Any] = {"weapon_item_id": None, "unarmed_strike": unarmed}
        if unarmed != "damage_option":  # Grapple/Shove: the target's save
            update |= {
                "save_ability": "strength",
                "shove_outcome": shove_outcome,
                "push_ft": 5 if shove_outcome == "push" else None,
            }
        sel = sel.model_copy(update=update)
    return proposal.model_copy(
        update={
            "check_label": "Strike back",
            "weapon_attack": sel,
            "reaction_to": retaliation.offer_for(creature.subject_id),
            "retaliation": RetaliationJudgment(
                source_remains_hidden=hidden_source,
                unseen_by_source=unseen_by_source,
                basis="it fought in the open" if not hidden_source else "smoke",
            ),
        }
    )


def _offers(
    hero: TurnCharacter,
    creature: TurnCreature,
    *weapons: Any,
    **kw: Any,
) -> list[RollProposal]:
    """Every way to strike back, as the GameMaster must offer it: each held
    melee weapon (the Club by default), then the Unarmed Strike's Damage
    option, then (where the binding types them, rules-glossary.md:1493) its
    Shove, pushing or knocking Prone, and its Grapple with a free hand."""
    from afterworlds.pipeline.rpg import grapple, grapple_ops

    held = (CLUB,) if not weapons else tuple(w for w in weapons if w is not None)
    kw.setdefault("hands", hands_for(*held))
    offers = [_offer(hero, creature, w, **kw) for w in (*held, None)]
    typed = grapple_ops._typed_option  # noqa: SLF001
    if typed(hero.index, grapple.SHOVE):
        offers += [
            _offer(hero, creature, None, unarmed=grapple.SHOVE, shove_outcome=o, **kw)
            for o in ("push", "prone")
        ]
    if typed(hero.index, grapple.GRAPPLE) and kw["hands"].free_hands:
        offers.append(_offer(hero, creature, None, unarmed=grapple.GRAPPLE, **kw))
    return offers


class _Table:
    """A decision source and backend dice: each answer in turn, each d20 face
    in turn, every other die *damage*; each operation scope recorded."""

    def __init__(
        self, answers: tuple[str, ...], d20s: tuple[int, ...], damage: int = 2
    ) -> None:
        self.answers, self.d20s, self.damage = list(answers), list(d20s), damage
        self.asked: list[Any] = []
        self.rolled: list[str] = []
        self.scopes: list[tuple[int, bool]] = []

    @contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        self.scopes.append((index, hidden))
        yield

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        if request.source_refs != (retaliation.SOURCE,):
            return None  # any other question (a knockout): the selection stands
        return self.answers.pop(0)

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        return self.roll(expression)

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        face = self.d20s.pop(0) if "d20" in expression else self.damage
        # Advantage or Disadvantage (2d20kh1/kl1): both dice show the face.
        faces = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=face)


def _play(
    hero: TurnCharacter,
    proposals: list[RollProposal],
    dice: Any,
    *creatures: TurnCreature,
    document: TurnCoordination | None = None,
) -> list[Any]:
    service = _service(
        _encounter(hero, *creatures) if document is None else document, *creatures
    )
    prepared = service.prepare_turn(STORY, hero, proposals, decisions=True)
    records: list[Any] = []
    service.resolve_turn(prepared, False, dice, records)
    return records


def _refusal(
    hero: TurnCharacter,
    proposals: list[RollProposal],
    *creatures: TurnCreature,
    document: TurnCoordination | None = None,
    decisions: bool = True,
) -> AdjudicationRefusal:
    service = _service(
        _encounter(hero, *creatures) if document is None else document, *creatures
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        service.prepare_turn(STORY, hero, proposals, decisions=decisions)
    return caught.value


def _question(request: Any) -> str:
    return " ".join([request.prompt, *(o.label for o in request.options)]).lower()


# ---------------------------------------------------------------------------
# The typed rule
# ---------------------------------------------------------------------------


def test_the_selected_c23_types_retaliation_and_the_historical_c22_does_not() -> None:
    c22 = c22_index()
    found_c22 = c22.component(retaliation.RETALIATION, "retaliation")
    assert found_c22 is not None
    assert not any(
        isinstance(f.fact, DamageTriggeredAttackFact) for f in found_c22.facts
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        retaliation.rule(c22)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert retaliation.RETALIATION in caught.value.detail
    assert not retaliation.typed(c22)
    found = retaliation.rule(typed_index())
    assert found.within_ft == 5
    assert list(found.authorities) == [f"feature:{retaliation.RETALIATION}"]


def test_on_the_historical_c22_an_offer_is_refused_before_any_die() -> None:
    hero, wolf = _berserker(c22_index()), _creature(hp=40)
    caught = _refusal(hero, [_bite(wolf, hero), *_offers(hero, wolf)], wolf)
    assert caught.kind is RefusalKind.MISSING_AUTHORITY
    assert retaliation.RETALIATION in caught.detail


# ---------------------------------------------------------------------------
# The player's choice
# ---------------------------------------------------------------------------


def test_a_hit_asks_and_striking_back_spends_the_reaction() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    dice = _Table((TAKE,), (19, 18))
    bite, offer, *_ = _play(hero, [_bite(wolf, hero), *_offers(hero, wolf)], dice, wolf)
    assert json.loads(bite.modifiers_json)["hit"] is True
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == ASKED
    assert asked.decider == ("character", str(hero.subject_id))
    # The question and the attack share the offer's one operation scope.
    assert dice.scopes.count((1, False)) == 1
    assert sum("d20" in r for r in dice.rolled) == 2
    assert offer.reaction is not None and offer.reaction.taken
    assert offer.reaction.trigger_id.startswith(retaliation.PREFIX)
    assert offer.check_label == retaliation.LABEL
    p = json.loads(offer.modifiers_json)
    assert p["operation"] == "weapon_attack"
    assert p["retaliation"]["choice"] == TAKE
    assert p["retaliation"]["judgment"]["source_remains_hidden"] is False
    assert f"feature:{retaliation.RETALIATION}" in p["retaliation"]["authorities"]


def test_damage_temporary_hit_points_absorb_still_asks() -> None:
    """The bite's 2 Piercing all lands on 20 temporary Hit Points: the
    character took damage, so Retaliation can answer it."""
    hero, wolf = _berserker(temporary=20), _creature(hp=40)
    dice = _Table((TAKE,), (19, 18))
    bite, offer, *_ = _play(hero, [_bite(wolf, hero), *_offers(hero, wolf)], dice, wolf)
    [hit] = json.loads(bite.modifiers_json)["damage"]
    assert hit["taken"] > 0
    assert len(dice.asked) == 1
    assert offer.reaction is not None and offer.reaction.taken


def _no_push() -> AuthorityIndex:
    """The selected release with the grapple rows untyped (as C27): a
    Multiattack's later attack states the creature within 5 feet, which an
    offered push could make stale
    (:func:`test_an_offered_push_moves_a_later_attack_on`). All of them, not
    the Shove's alone: a Grapple left typed certifies the grapple rules, which
    a partial strip would change."""
    from tests.pipeline.rpg.test_grapple import untyped

    return untyped(base=typed_index())


def test_an_offered_push_moves_a_later_attack_on() -> None:
    """Typed, a Shove's push is one way to strike back after the Bite; the
    Claw then states the bear within 5 feet, which that push could change, so
    the Claw needs a later Turn (the Turn's spatial check), the offers' own
    alternatives aside."""
    hero, bear = _berserker(), _creature("animals.brown_bear", hp=60)
    proposals = [
        _bite(bear, hero, entry="Bite", multiattack=True),
        *_offers(hero, bear),
        _bite(bear, hero, entry="Claw", multiattack=True),
        *_offers(hero, bear),
    ]
    caught = _refusal(hero, proposals, bear)
    assert caught.kind is RefusalKind.INVALID_SELECTION
    assert "an earlier operation of this turn can move" in caught.detail


def test_letting_it_go_spends_nothing_so_the_next_hit_asks_again() -> None:
    """A Brown Bear's Multiattack with an offer after each attack: the player
    lets the first go and strikes back after the second (no push typed: see
    :func:`test_an_offered_push_moves_a_later_attack_on`)."""
    hero, bear = _berserker(_no_push()), _creature("animals.brown_bear", hp=60)
    proposals = [
        _bite(bear, hero, entry="Bite", multiattack=True),
        *_offers(hero, bear),
        _bite(bear, hero, entry="Claw", multiattack=True),
        *_offers(hero, bear),
    ]
    dice = _Table((LET_GO, TAKE), (19, 19, 18))
    records = _play(hero, proposals, dice, bear)
    assert len(dice.asked) == 2
    claw = 1 + len(_offers(hero, bear))
    declined, taken = records[1], records[claw + 1]
    assert declined.reaction is not None and not declined.reaction.taken
    assert json.loads(declined.modifiers_json)["operation"] == "decline_reaction"
    assert declined.raw_rolls == ()
    # Shown (the player chose), naming nothing of the bear or the judgment.
    view = D20RulesSystemAdapter().to_writer_view(declined)
    seen = f"{view.check_label} {view.player_facing_summary}".lower()
    for secret in ("bear", "bite", str(bear.subject_id), "open"):
        assert secret not in seen, secret
    assert taken.reaction is not None and taken.reaction.taken


def test_after_striking_back_a_second_hit_asks_nothing() -> None:
    """The Reaction is spent in the Turn: the Claw's offer is not triggered
    (no push typed, as above)."""
    hero, bear = _berserker(_no_push()), _creature("animals.brown_bear", hp=60)
    proposals = [
        _bite(bear, hero, entry="Bite", multiattack=True),
        *_offers(hero, bear),
        _bite(bear, hero, entry="Claw", multiattack=True),
        *_offers(hero, bear),
    ]
    dice = _Table((TAKE,), (19, 18, 19))
    records = _play(hero, proposals, dice, bear)
    assert len(dice.asked) == 1
    assert records[1].reaction is not None and records[1].reaction.taken
    claw = 1 + len(_offers(hero, bear))
    for after in records[claw + 1 :]:
        p = json.loads(after.modifiers_json)
        assert (p["retaliation"], p["reason"]) == ("not_triggered", "reaction_spent")
        assert after.reaction is None


def test_the_player_chooses_the_weapon_among_the_offers() -> None:
    hero, wolf = _berserker(items=(CLUB, HANDAXE)), _creature(hp=40)
    proposals = [_bite(wolf, hero), *_offers(hero, wolf, CLUB, HANDAXE)]
    dice = _Table((f"{retaliation.TAKE}:1",), (19, 18))
    _, club, axe, unarmed, *_ = _play(hero, proposals, dice, wolf)
    [asked] = dice.asked
    # Two weapons in hand, no free hand: no Grapple, Shove's two outcomes.
    assert [o.option_id for o in asked.options] == [
        *(f"{retaliation.TAKE}:{i}" for i in range(len(proposals) - 1)),
        LET_GO,
    ]
    assert len(proposals) - 1 == 5
    assert [o.label for o in asked.options][:3] == [
        "Strike back with your club",
        "Strike back with your handaxe",
        "Strike back with an Unarmed Strike (damage)",
    ]
    assert json.loads(unarmed.modifiers_json)["retaliation"] == "not_chosen"
    assert club.visibility is RollVisibility.HIDDEN and club.raw_rolls == ()
    assert json.loads(club.modifiers_json)["retaliation"] == "not_chosen"
    assert axe.reaction is not None and axe.reaction.taken
    assert json.loads(axe.modifiers_json)["weapon"] == HANDAXE.record_key


# ---------------------------------------------------------------------------
# Not triggered: nothing asked, rolled or spent
# ---------------------------------------------------------------------------


def test_a_miss_asks_nothing_and_leaves_a_hidden_record() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    dice = _Table((), (1,))
    _, offer, unarmed, *_ = _play(
        hero, [_bite(wolf, hero), *_offers(hero, wolf)], dice, wolf
    )
    assert dice.asked == []
    assert json.loads(unarmed.modifiers_json)["reason"] == "no_damage"
    assert len(dice.rolled) == 1  # the bite's d20 only
    assert offer.visibility is RollVisibility.HIDDEN and offer.reaction is None
    p = json.loads(offer.modifiers_json)
    assert (p["retaliation"], p["reason"]) == ("not_triggered", "no_damage")
    view = D20RulesSystemAdapter().to_writer_view(offer)
    assert view.player_facing_summary == "The scene continues."


def test_a_source_beyond_5_feet_needs_no_offer() -> None:
    """The Centaur Trooper's Pike (reach 10 ft) from 10 feet away."""
    hero, centaur = _berserker(), _centaur()
    dice = _Table((), (19,))
    pike = _bite(centaur, hero, entry="Pike", target_within_5_feet=False)
    [hit] = _play(hero, [pike], dice, centaur)
    assert dice.asked == [] and json.loads(hit.modifiers_json)["hit"] is True


def test_a_reach_attack_must_state_the_distance() -> None:
    hero, centaur = _berserker(), _centaur()
    caught = _refusal(hero, [_bite(centaur, hero, entry="Pike")], centaur)
    assert caught.kind is RefusalKind.MISSING_STATE
    assert "target_within_5_feet" in caught.detail


def test_a_spent_reaction_needs_no_offer_and_refuses_one() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    spent = _encounter(hero, wolf, spent=True)
    [_] = _play(hero, [_bite(wolf, hero)], _Table((), (19,)), wolf, document=spent)
    caught = _refusal(
        hero, [_bite(wolf, hero), *_offers(hero, wolf)], wolf, document=spent
    )
    assert caught.kind is RefusalKind.INVALID_SELECTION
    assert "already spent" in caught.detail


# ---------------------------------------------------------------------------
# Refused before any die
# ---------------------------------------------------------------------------


def _without_judgment(hero: TurnCharacter, wolf: TurnCreature) -> RollProposal:
    return _offer(hero, wolf).model_copy(update={"retaliation": None})


def _against_another(
    hero: TurnCharacter, wolf: TurnCreature, other: TurnCreature
) -> RollProposal:
    return _offer(hero, other).model_copy(
        update={"reaction_to": retaliation.offer_for(wolf.subject_id)}
    )


@pytest.mark.parametrize(
    ("offers", "detail"),
    [
        (lambda h, w, o: [], "offer it right after it"),
        (lambda h, w, o: [_without_judgment(h, w)], "source remains hidden"),
        (lambda h, w, o: [_against_another(h, w, o)], "the creature that dealt"),
        (
            lambda h, w, o: [_offer(h, w, range="within_normal_range")],
            "one melee attack",
        ),
    ],
)
def test_an_eligible_hit_without_a_legal_offer_is_refused(
    offers: Any, detail: str
) -> None:
    hero, wolf, other = _berserker(), _creature(hp=40), _creature(hp=40)
    proposals = [_bite(wolf, hero), *offers(hero, wolf, other)]
    caught = _refusal(hero, proposals, wolf, other)
    assert caught.kind in (RefusalKind.INVALID_SELECTION, RefusalKind.MISSING_STATE)
    assert detail.lower() in caught.detail.lower()


def _outside(creature: TurnCreature) -> TurnCoordination:
    """The creature's turn begun with no encounter running."""
    doc, _ = coordination.apply_edge(
        TurnCoordination(), "begin", _ref(creature), begun_this_turn=False
    )
    assert doc.encounter is None
    return doc


@pytest.mark.parametrize("in_encounter", [False, True])
def test_an_unchosen_subclass_barbarian_10_refuses_a_bite_pointing_to_repair(
    in_encounter: bool,
) -> None:
    """Retaliation is the Berserker's (Barbarian 10): a sheet recording no
    subclass may hold it. Typed, the damage preflight leaves it to the
    Turn's check, which must refuse rather than resolve the bite silently
    (#231 AC2), in an encounter or out of one."""
    hero, wolf = _berserker(subclass=None), _creature(hp=40)
    document = None if in_encounter else _outside(wolf)
    caught = _refusal(hero, [_bite(wolf, hero)], wolf, document=document)
    assert caught.kind is RefusalKind.MISSING_STATE
    assert "records no subclass" in caught.detail
    assert retaliation.RETALIATION in caught.detail


def test_an_unchosen_subclass_barbarian_9_is_bitten_outside_an_encounter() -> None:
    """Below Retaliation's gain level nothing is unsettled: the bite plays."""
    hero, wolf = _berserker(subclass=None, level=9), _creature(hp=40)
    dice = _Table((), (19,))
    [hit] = _play(hero, [_bite(wolf, hero)], dice, wolf, document=_outside(wolf))
    assert dice.asked == [] and json.loads(hit.modifiers_json)["hit"] is True


def test_an_unchosen_subclass_barbarian_10_beyond_5_feet_plays() -> None:
    """Retaliation answers only damage from within 5 feet: a reach attack
    stated from 10 feet away is not one it could answer."""
    hero, centaur = _berserker(subclass=None), _centaur()
    dice = _Table((), (19,))
    pike = _bite(centaur, hero, entry="Pike", target_within_5_feet=False)
    [hit] = _play(hero, [pike], dice, centaur, document=_outside(centaur))
    assert dice.asked == [] and json.loads(hit.modifiers_json)["hit"] is True


def test_a_recorded_berserker_outside_an_encounter_still_refuses_as_before() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    caught = _refusal(hero, [_bite(wolf, hero)], wolf, document=_outside(wolf))
    assert caught.kind is RefusalKind.INVALID_SELECTION
    assert "only in an encounter" in caught.detail


def test_without_a_sequence_the_player_cannot_be_asked() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    caught = _refusal(
        hero, [_bite(wolf, hero), *_offers(hero, wolf)], wolf, decisions=False
    )
    assert caught.kind is RefusalKind.UNSUPPORTED_CAPABILITY


# ---------------------------------------------------------------------------
# Privacy and the GameMaster's judgment
# ---------------------------------------------------------------------------


def test_a_hidden_hit_is_offered_naming_nothing_of_it() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    bite = _bite(wolf, hero).model_copy(update={"visibility": RollVisibility.HIDDEN})
    dice = _Table((TAKE,), (19, 18))
    _, offer, *_ = _play(hero, [bite, *_offers(hero, wolf)], dice, wolf)
    [asked] = dice.asked
    question = _question(asked)
    for secret in ("wolf", "bite", "piercing", "19", str(wolf.subject_id)):
        assert secret not in question, secret
    view = D20RulesSystemAdapter().to_writer_view(offer)
    assert "wolf" not in view.player_facing_summary.lower()
    assert view.check_label == "Club attack"


def test_a_source_judged_hidden_gives_the_typed_disadvantage() -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    dice = _Table((TAKE,), (19, 18))
    _, offer, *_ = _play(
        hero, [_bite(wolf, hero), *_offers(hero, wolf, hidden_source=True)], dice, wolf
    )
    p = json.loads(offer.modifiers_json)
    assert "play.combat/unseen_target" in p["disadvantage_sources"]
    assert p["retaliation"]["judgment"]["basis"] == "smoke"


# ---------------------------------------------------------------------------
# The save-effect route
# ---------------------------------------------------------------------------


def _centaur() -> TurnCreature:
    """A Centaur Trooper with Trampling Charge unspent (its recorded usage
    counters, none expended): with no map, the charge is its own use."""
    centaur = _creature("monsters.centaur.centaur_trooper", hp=45)
    state = centaur.stored.state.model_copy(update={"usage_counters": ()})
    return dataclasses.replace(
        centaur, stored=dataclasses.replace(centaur.stored, state=state)
    )


def _charge(
    centaur: TurnCreature, hero: TurnCharacter, near: tuple[Any, ...] | None
) -> RollProposal:
    return RollProposal(
        check_label="Trampling Charge",
        subsystem_tag="trample",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=SubjectRef(kind="creature", subject_id=centaur.subject_id),
            entry="Trampling Charge",
            targets=(SubjectRef(kind="character", subject_id=hero.subject_id),),
            targets_within_5_feet=near,
        ),
    )


def test_a_creature_s_save_effect_damage_offers_it_too() -> None:
    """The Centaur Trooper's Trampling Charge (DC 14 Strength; failure 1d6 + 4
    Bludgeoning and Prone) on a Berserker 10 it entered: the failed save's
    damage asks, and the Prone character strikes back with Disadvantage."""
    hero, centaur = _berserker(), _centaur()
    me = SubjectRef(kind="character", subject_id=hero.subject_id)
    dice = _Table((TAKE,), (2, 18))
    charge, offer, *_ = _play(
        hero, [_charge(centaur, hero, (me,)), *_offers(hero, centaur)], dice, centaur
    )
    [target] = json.loads(charge.modifiers_json)["targets"]
    assert target["damage"]["taken"] > 0
    assert len(dice.asked) == 1
    assert offer.reaction is not None and offer.reaction.taken


def test_a_save_effect_must_state_the_distance() -> None:
    hero, centaur = _berserker(), _centaur()
    caught = _refusal(hero, [_charge(centaur, hero, None)], centaur)
    assert caught.kind is RefusalKind.MISSING_STATE
    assert "targets_within_5_feet" in caught.detail


# ---------------------------------------------------------------------------
# The creature's later attacks
# ---------------------------------------------------------------------------


def test_a_retaliation_that_drops_the_creature_lapses_its_other_attack() -> None:
    """The bear at 1 Hit Point: the Retaliation drops it, so its Claw never
    comes (no die), and the offer after it is not triggered (no push typed,
    as above)."""
    hero, bear = _berserker(_no_push()), _creature("animals.brown_bear", hp=1)
    proposals = [
        _bite(bear, hero, entry="Bite", multiattack=True),
        *_offers(hero, bear),
        _bite(bear, hero, entry="Claw", multiattack=True),
        *_offers(hero, bear),
    ]
    dice = _Table((TAKE,), (19, 18))
    records = _play(hero, proposals, dice, bear)
    at = 1 + len(_offers(hero, bear))
    claw, after = records[at], records[at + 1]
    assert claw.raw_rolls == ()
    assert json.loads(claw.modifiers_json).get("lapsed") == "not_triggered"
    assert json.loads(after.modifiers_json)["retaliation"] == "not_triggered"
    assert sum(r.source_refs == (retaliation.SOURCE,) for r in dice.asked) == 1


# ---------------------------------------------------------------------------
# A paused sequence: the question persists, the dice are served again
# ---------------------------------------------------------------------------


class _Backend:
    def __init__(self, d20: int, damage: int = 2) -> None:
        self.d20, self.damage = d20, damage

    def roll(self, expression: str) -> DiceResult:
        face = self.d20 if "d20" in expression else self.damage
        faces = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=face)


@pytest.mark.parametrize("answer", [TAKE, LET_GO])
def test_the_question_pauses_and_resumes_on_the_same_dice(answer: str) -> None:
    hero, wolf = _berserker(), _creature(hp=40)
    service = _service(_encounter(hero, wolf), wolf)
    prepared = service.prepare_turn(
        STORY, hero, [_bite(wolf, hero), *_offers(hero, wolf)], decisions=True
    )

    def dice(d20: int, **kw: Any) -> SequenceDice:
        return SequenceDice(
            backend=_Backend(d20),  # type: ignore[arg-type]
            sequence_id=UUID("00000000-0000-0000-0000-00000000e7a2"),
            actor=("character", str(hero.subject_id)),
            player_rolls=False,
            holders={},
            **kw,
        )

    first = dice(19)
    with pytest.raises(PlayerInputRequired) as paused:
        service.resolve_turn(prepared, False, first, [])
    assert paused.value.decision is not None
    snapshot, op, index = paused.value.decision
    assert op == 1
    assert [o.option_id for o in snapshot.options] == ASKED
    stored: dict[int, list[Any]] = {}
    for step in first.new_steps:
        if step.roll is not None:
            stored.setdefault(step.roll.snapshot.operation_index, []).append(step.roll)
    assert list(stored) == [0]  # the bite's dice only, before the question
    accept = AcceptedDecision(snapshot, answer, op, index)
    # A backend that would miss: the bite is served from the store.
    resumed = dice(2, rolls=dict(stored), accept=accept)
    records: list[Any] = []
    service.resolve_turn(prepared, False, resumed, records)
    bite, offer, *_ = records
    assert json.loads(bite.modifiers_json)["hit"] is True
    assert offer.reaction is not None and offer.reaction.taken is (answer == TAKE)
    for step in resumed.new_steps:
        if step.roll is not None:
            stored.setdefault(step.roll.snapshot.operation_index, []).append(step.roll)
    again: list[Any] = []
    service.resolve_turn(
        prepared, False, dice(2, rolls=stored, decisions={op: [accept]}), again
    )
    assert [r.modifiers_json for r in again] == [r.modifiers_json for r in records]
    assert [r.sheet_effects for r in again] == [r.sheet_effects for r in records]


# ---------------------------------------------------------------------------
# The Unarmed Strike (C23's amended glossary.unarmed_strike, section 5)
# ---------------------------------------------------------------------------


def _strength_modifier(hero: TurnCharacter) -> int:
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg.grants import ability_score

    assert hero.index is not None
    score, _ = ability_score(hero.index, hero.stored.state, AbilityScore.STRENGTH)
    return (score - 10) // 2


def test_with_no_weapon_in_hand_the_unarmed_strike_is_their_one_way() -> None:
    """Nothing held: the only ways are the Unarmed Strike's (Damage, Shove
    push and Prone, Grapple); its Damage option hits with Strength plus
    Proficiency Bonus, dealing 1 plus Strength Bludgeoning with no die to
    roll or double."""
    hero, wolf = _berserker(items=()), _creature(hp=40)
    dice = _Table((TAKE,), (19, 18))
    _, offer, *_ = _play(
        hero, [_bite(wolf, hero), *_offers(hero, wolf, None)], dice, wolf
    )
    [asked] = dice.asked
    labels = [o.label for o in asked.options]
    assert labels[0] == "Strike back with an Unarmed Strike (damage)"
    assert len(labels) == 5 and labels[-1] == "Let it go"
    p = json.loads(offer.modifiers_json)
    strength = _strength_modifier(hero)
    assert p["weapon"] == UNARMED and p["ability"] == "strength"
    assert set(p["breakdown"]) == {"strength_modifier", "proficiency_bonus"}
    assert p["breakdown"]["strength_modifier"] == strength
    assert p["damage_rolls"] == []
    assert p["damage"]["taken"] == max(0, 1 + strength)
    assert f"rule:{UNARMED}" in p["templates"]
    assert offer.reaction is not None and offer.reaction.taken
    assert sum("d20" in r for r in dice.rolled) == 2  # the bite's and theirs


def test_a_raging_unarmed_strike_adds_rage_damage() -> None:
    """Rage Damage is typed for an attack using Strength with a weapon or an
    Unarmed Strike: a Berserker 10 adds 3 to the 1 plus Strength."""
    from tests.pipeline.rpg.test_rage import _rage_effect, _with_state

    calm = _berserker(items=())
    hero = _with_state(calm, active_effects=(_rage_effect(calm),))
    wolf = _creature(hp=40)
    dice = _Table((TAKE,), (19, 18))
    _, offer, *_ = _play(
        hero, [_bite(wolf, hero), *_offers(hero, wolf, None)], dice, wolf
    )
    p = json.loads(offer.modifiers_json)
    assert p["rage"]["damage_bonus"] == 3
    assert p["damage"]["taken"] == max(0, 1 + _strength_modifier(hero) + 3)


def test_the_prone_character_s_unarmed_strike_keeps_the_disadvantage() -> None:
    """After the Trampling Charge leaves them Prone, the Unarmed Strike they
    choose rolls with Prone's typed Disadvantage, as a weapon would."""
    hero, centaur = _berserker(), _centaur()
    me = SubjectRef(kind="character", subject_id=hero.subject_id)
    dice = _Table((TAKE_UNARMED,), (2, 18))
    _, club, unarmed, *_ = _play(
        hero, [_charge(centaur, hero, (me,)), *_offers(hero, centaur)], dice, centaur
    )
    p = json.loads(unarmed.modifiers_json)
    assert p["weapon"] == UNARMED
    assert any("prone" in s for s in p["disadvantage_sources"])
    assert dice.rolled[-1] == "2d20kl1"
    assert json.loads(club.modifiers_json)["retaliation"] == "not_chosen"


def _split(proposals: list[RollProposal], at: int, **update: Any) -> list[RollProposal]:
    return [
        p.model_copy(update=update) if i == at else p for i, p in enumerate(proposals)
    ]


def _hidden_judgment() -> RetaliationJudgment:
    return RetaliationJudgment(
        source_remains_hidden=True, unseen_by_source=False, basis="smoke"
    )


@pytest.mark.parametrize(
    ("offers", "detail"),
    [
        (lambda h, w: _offers(h, w)[:1], f"also {UNARMED} (damage_option)"),
        (
            lambda h, w: [
                _offer(h, w, CLUB, hands=hands_for(CLUB, HANDAXE)),
                _offer(h, w, None, hands=hands_for(CLUB, HANDAXE)),
            ],
            "also equipment.weapons.handaxe",
        ),
        (
            lambda h, w: [
                _offer(h, w, HANDAXE, hands=hands_for(CLUB)),
                _offer(h, w, None, hands=hands_for(CLUB)),
            ],
            "in their hands",
        ),
        (
            lambda h, w: [*_offers(h, w), *_offers(h, w)[1:]],
            "each way to strike back once",
        ),
        (
            lambda h, w: _split(_offers(h, w), 1, retaliation=_hidden_judgment()),
            "one judgment",
        ),
        (
            lambda h, w: _split(_offers(h, w), 1, visibility=RollVisibility.HIDDEN),
            "one judgment and visibility",
        ),
        (
            lambda h, w: [
                _offer(h, w, CLUB, hands=hands_for(CLUB)),
                _offer(h, w, None, hands=hands_for(CLUB), cover="half"),
            ],
            "same scene",
        ),
        (
            lambda h, w: [
                _offer(h, w, CLUB, hands=hands_for(CLUB), mastery=True),
                _offer(h, w, None, hands=hands_for(CLUB)),
            ],
            "leaves mastery to the player",
        ),
    ],
)
def test_the_gamemaster_can_neither_narrow_nor_split_the_choice(
    offers: Any, detail: str
) -> None:
    hero, wolf = _berserker(items=(CLUB, HANDAXE)), _creature(hp=40)
    caught = _refusal(hero, [_bite(wolf, hero), *offers(hero, wolf)], wolf)
    assert caught.kind is RefusalKind.INVALID_SELECTION
    assert detail.lower() in caught.detail.lower()


@pytest.mark.parametrize(
    ("at", "condition"), [(2, None), (3, "prone"), (4, "grappled")]
)
def test_a_typed_shove_or_grapple_can_be_the_retaliation(
    at: int, condition: str | None
) -> None:
    """Typed (C28), the Unarmed Strike's Shove and Grapple are ways to strike
    back: offered (Club, Damage, Shove push, Shove Prone, Grapple with the
    free hand), the one chosen is made; the wolf fails its Strength save.
    The push (the one alternative that moves anything) is pushed 5 feet."""
    hero, wolf = _berserker(), _creature(hp=40)
    offers = _offers(hero, wolf)
    assert len(offers) == 5
    dice = _Table((f"{retaliation.TAKE}:{at}",), (19, 1))
    records = _play(hero, [_bite(wolf, hero), *offers], dice, wolf)
    taken = records[1 + at]
    assert taken.reaction is not None and taken.reaction.taken
    applied = [e for e in taken.sheet_effects if e.operation == "apply_condition"]
    if condition is None:
        assert not applied and "push" in taken.modifiers_json
    else:
        assert condition in json.dumps([json.loads(e.value_json) for e in applied])
    others = [r for i, r in enumerate(records[1:]) if i != at]
    assert [json.loads(r.modifiers_json)["retaliation"] for r in others] == [
        "not_chosen"
    ] * 4


@pytest.mark.parametrize(
    ("option", "outcome"), [("grapple_option", None), ("shove_option", "prone")]
)
def test_an_untyped_grapple_or_shove_is_no_way_to_strike_back(
    option: str, outcome: str | None
) -> None:
    """On a binding typing no grapple rows (as C27 did), only Damage is the
    Unarmed Strike's way, and an offered Grapple or Shove is refused before
    any die."""
    from tests.pipeline.rpg.test_grapple import untyped

    hero, wolf = _berserker(untyped(base=typed_index())), _creature(hp=40)
    offers = _offers(hero, wolf)
    assert len(offers) == 2
    unarmed = offers[1]
    sel = unarmed.weapon_attack
    assert sel is not None
    held = unarmed.model_copy(
        update={
            "weapon_attack": sel.model_copy(
                update={
                    "unarmed_strike": option,
                    "save_ability": "strength",
                    "shove_outcome": outcome,
                }
            )
        }
    )
    caught = _refusal(hero, [_bite(wolf, hero), offers[0], held], wolf)
    assert caught.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert f"{UNARMED}/{option}" in caught.detail
    assert "prose" in caught.detail


def test_without_typed_unarmed_strike_facts_the_offer_is_refused() -> None:
    hero, wolf = _berserker(untyped_unarmed_index()), _creature(hp=40)
    caught = _refusal(hero, [_bite(wolf, hero), *_offers(hero, wolf)], wolf)
    assert caught.kind is RefusalKind.MISSING_AUTHORITY
    assert UNARMED in caught.detail


def test_an_unarmed_strike_outside_retaliation_is_an_ordinary_attack() -> None:
    """#231 M2 lifted the Retaliation-only hold: the same typed Damage option
    prepares as any attack (its economy is the Attack action's)."""
    from afterworlds.pipeline.rpg import attacks

    hero, wolf = _berserker(), _creature(hp=40)
    unarmed = _offers(hero, wolf)[1]  # the Damage option
    plain = unarmed.model_copy(update={"reaction_to": None, "retaliation": None})
    prepared = attacks.prepare(plain, hero, {("creature", str(wolf.subject_id)): wolf})
    assert prepared.weapon == UNARMED


@pytest.mark.parametrize(
    ("hidden_source", "unseen_by_source", "advantage", "disadvantage"),
    [
        (False, False, [], []),
        (True, False, [], ["play.combat/unseen_target"]),
        (False, True, ["play.combat/unseen_attacker"], []),
        (
            True,
            True,
            ["play.combat/unseen_attacker"],
            ["play.combat/unseen_target"],
        ),
    ],
)
@pytest.mark.parametrize("visibility", [RollVisibility.SHOWN, RollVisibility.HIDDEN])
def test_the_unseen_rules_follow_the_judgment_never_the_visibility(
    hidden_source: bool,
    unseen_by_source: bool,
    advantage: list[str],
    disadvantage: list[str],
    visibility: RollVisibility,
) -> None:
    """Attacking a target you can't see has Disadvantage; one that can't see
    you, Advantage; both cancel (play.combat). Only the GameMaster's one
    judgment decides, for either means; the creature's roll's visibility
    never does, and the question carries none of it."""
    hero, wolf = _berserker(), _creature(hp=40)
    bite = _bite(wolf, hero).model_copy(update={"visibility": visibility})
    offers = _offers(
        hero, wolf, hidden_source=hidden_source, unseen_by_source=unseen_by_source
    )
    for answer, at in ((TAKE, 1), (TAKE_UNARMED, 2)):
        dice = _Table((answer,), (19, 18))
        records = _play(hero, [bite, *offers], dice, wolf)
        p = json.loads(records[at].modifiers_json)
        assert [s for s in p["advantage_sources"] if "unseen" in s] == advantage
        assert [s for s in p["disadvantage_sources"] if "unseen" in s] == disadvantage
        # The wolf's Bite leaves them Prone too: every source counts, and
        # Advantage and Disadvantage together cancel.
        adv, dis = bool(p["advantage_sources"]), bool(p["disadvantage_sources"])
        expected = "1d20" if adv == dis else "2d20kh1" if adv else "2d20kl1"
        assert [r for r in dice.rolled if "d20" in r][1] == expected  # theirs
        question = _question(dice.asked[0])
        for secret in ("hidden", "see", "smoke", "open", "wolf"):
            assert secret not in question, secret
