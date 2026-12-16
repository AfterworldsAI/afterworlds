"""#231 M1 (CRD Issue 15d): the four stat blocks that print no Initiative
entry enter a fight where their spell places them, on their creator's count
and with no die (:mod:`afterworlds.pipeline.rpg.created_turns`).

*Animate Objects*, *Giant Insect* and *Summon Dragon*: "shares your
Initiative count and takes its turn immediately after yours". *Find Steed*:
"shares your Initiative count", "functions as a controlled mount while you
ride it", and "If you have the Incapacitated condition, the steed takes its
turn immediately after yours and acts independently". With its creator
capable, whether anyone rides it is the GameMaster's contextual fact
(``riding``, Owner Decision 2026-12-05 D2 a): unridden, it shares its
creator's count, a tie the tie order settles; ridden, or not stated, it is
refused before any die, as each of its turns begins too.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    GrantSource,
    SummonOrigin,
    TurnCoordination,
)
from afterworlds.models.rpg import (
    DiceResult,
    EncounterSelection,
    RollProposal,
    RollVisibility,
    SteedRiding,
    SubjectRef,
)
from afterworlds.pipeline.rpg import encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _order,
    _refused,
    _resolve,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

GOBLIN = "monsters.goblins.goblin_warrior"  # printed Initiative +2
ARCHMAGE = "monsters.mages.archmage"  # printed Initiative +7
#: Each spell creature that takes its turn immediately after its creator's.
AFTER = {
    "spells.animate_objects.animated_object": "spells.animate_objects",
    "spells.giant_insect.giant_insect": "spells.giant_insect",
    "spells.summon_dragon.draconic_spirit": "spells.summon_dragon",
}
STEED = "spells.find_steed.otherworldly_steed"


def _summoned(
    template: str, spell: str, creator: UUID | None, component: str = "effect"
) -> TurnCreature:
    made = _creature(template)
    state = made.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key=spell, component_key=component),
                summoner_subject=creator,
            )
        }
    )
    return dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=state)
    )


def _incapacitated(condition: str = "incapacitated") -> Any:
    return _attacker(
        conditions=(
            ConditionInstance(
                instance_id="down",
                condition=ConditionKind(condition),
                visibility="visible",  # type: ignore[arg-type]
            ),
        )
    )


def _placed(record: Any) -> list[dict[str, Any]]:
    return list(json.loads(record.modifiers_json)["placed"])


def _id(subject: Any) -> str:
    return str(subject.subject_id)


# ---------------------------------------------------------------------------
# Immediately after the creator
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("template", "spell"), sorted(AFTER.items()))
def test_it_takes_its_turn_immediately_after_its_creator_with_no_die(
    template: str, spell: str
) -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    made = _summoned(template, spell, wizard.subject_id)
    # The tie order puts it first and the goblin before the wizard: neither
    # moves it from behind its creator.
    dice = _dice(10, 10)  # the wizard's 12, the goblin's 12
    record = _resolve(
        wizard,
        _start([wizard, goblin, made], tie_order=[made, goblin, wizard]),
        dice,
        goblin,
        made,
    )
    assert dice.calls == ["1d20", "1d20"]  # no die for it
    assert record.raw_rolls == (10, 10)
    assert _order(record) == [(_id(goblin), 12), (_id(wizard), 12), (_id(made), 12)]
    [entry] = _placed(record)
    assert entry == {
        "member": {"kind": "creature", "subject_id": _id(made)},
        "creator": {"kind": "character", "subject_id": _id(wizard)},
        "source": spell,
        "turn": "after_creator",
        "immediately_after_creator": True,
        "unseen": False,
        "total": 12,
        "templates": entry["templates"],
        "authority": entry["authority"],
    }
    # Its certified stat block, and the creating component it was placed by.
    assert list(entry["templates"]) == [f"creature:{_id(made)}"]
    assert list(entry["authority"]) == [f"{spell}/effect"]
    rolled = json.loads(record.modifiers_json)["rolls"]
    assert all(_id(made) not in json.dumps(r["members"]) for r in rolled)


def test_several_of_one_creator_follow_it_in_the_tie_order() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    spell = "spells.animate_objects"
    one, two = (
        _summoned(f"{spell}.animated_object", spell, wizard.subject_id)
        for _ in range(2)
    )
    dice = _dice(15, 3)  # the wizard's 17, the goblin's 5
    record = _resolve(
        wizard,
        _start([wizard, one, goblin, two], tie_order=[two, goblin, wizard, one]),
        dice,
        goblin,
        one,
        two,
    )
    assert dice.calls == ["1d20", "1d20"]
    assert _order(record) == [
        (_id(wizard), 17),
        (_id(two), 17),
        (_id(one), 17),
        (_id(goblin), 5),
    ]


def test_a_creature_creator_is_followed_and_its_hidden_die_stays_its_own() -> None:
    """An Archmage the party has not seen summons a dragon spirit it has:
    only the Archmage's die is rolled, hidden; the spirit has none to show,
    and the Writer gets no number."""

    class Described:
        def __init__(self) -> None:
            self.drawn: list[tuple[str, tuple[str, str], bool]] = []

        def roll(self, expression: str) -> DiceResult:  # pragma: no cover
            raise AssertionError("every die here is described")

        def roll_described(self, expression: str, described: Any) -> DiceResult:
            self.drawn.append((expression, described.roller, described.hidden))
            return DiceResult(expression=expression, raw_rolls=(10,), chosen=10)

    wizard, mage = _attacker(), _creature(ARCHMAGE)
    spirit = _summoned(
        "spells.summon_dragon.draconic_spirit", "spells.summon_dragon", mage.subject_id
    )
    proposal = _start([wizard, mage, spirit], tie_order=[wizard, spirit, mage])
    assert proposal.encounter is not None
    hidden = proposal.model_copy(
        update={
            "encounter": EncounterSelection.model_validate(
                {
                    **proposal.encounter.model_dump(mode="json"),
                    "unseen": [{"kind": "creature", "subject_id": _id(mage)}],
                }
            )
        }
    )
    dice = Described()
    record = D20RulesSystemAdapter().resolve_roll(
        hidden, wizard, None, dice, False, _subjects(mage, spirit)
    )
    assert dice.drawn == [
        ("1d20", ("character", _id(wizard)), False),
        ("1d20", ("creature", _id(mage)), True),
    ]
    assert _order(record) == [(_id(mage), 17), (_id(spirit), 17), (_id(wizard), 12)]
    [entry] = _placed(record)
    assert (entry["creator"]["subject_id"], entry["unseen"]) == (_id(mage), False)
    # The Writer gets the entry, never a total (the order is the
    # coordination's); the record's own dice are the two rolled.
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert (view.total, view.dc, view.outcome) == (None, None, None)
    assert record.raw_rolls == (10, 10)


def test_an_unseen_spirit_is_recorded_unseen_and_rolls_nothing() -> None:
    wizard = _attacker()
    spirit = _summoned(
        "spells.summon_dragon.draconic_spirit",
        "spells.summon_dragon",
        wizard.subject_id,
    )
    proposal = _start([wizard, spirit])
    assert proposal.encounter is not None
    unseen = proposal.model_copy(
        update={
            "encounter": EncounterSelection.model_validate(
                {
                    **proposal.encounter.model_dump(mode="json"),
                    "unseen": [{"kind": "creature", "subject_id": _id(spirit)}],
                }
            )
        }
    )
    dice = _dice(10)
    record = _resolve(wizard, unseen, dice, spirit)
    assert dice.calls == ["1d20"]
    assert [(e["unseen"], e["total"]) for e in _placed(record)] == [(True, 12)]


# ---------------------------------------------------------------------------
# Find Steed
# ---------------------------------------------------------------------------


def _ride(proposal: Any, *calls: tuple[Any, bool]) -> Any:
    """*proposal* with the GameMaster's riding facts on its encounter."""
    assert proposal.encounter is not None
    return proposal.model_copy(
        update={
            "encounter": proposal.encounter.model_copy(
                update={
                    "riding": tuple(
                        SteedRiding(steed=_sref(s), ridden=r) for s, r in calls
                    )
                }
            )
        }
    )


def _sref(subject: Any) -> SubjectRef:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _join_refused(proposal: Any, actor: Any, document: Any, *read: Any) -> Any:
    dice = _dice()
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            proposal, actor, None, dice, False, _subjects(*read), document
        )
    assert dice.calls == []
    return caught.value


@pytest.mark.parametrize("first", ["steed", "wizard"])
def test_an_unridden_steed_shares_its_capable_creators_count_by_the_tie_order(
    first: str,
) -> None:
    """D2 a: nobody rides it and its creator is capable, so it takes its own
    turn on its creator's count, ordered by the tie order as any tie."""
    wizard, goblin = _attacker(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    ties = [steed, wizard, goblin] if first == "steed" else [wizard, goblin, steed]
    dice = _dice(15, 3)
    record = _resolve(
        wizard,
        _ride(_start([wizard, goblin, steed], tie_order=ties), (steed, False)),
        dice,
        goblin,
        steed,
    )
    assert dice.calls == ["1d20", "1d20"]  # none for the steed
    pair = [(_id(steed), 17), (_id(wizard), 17)]
    assert _order(record) == [
        *(pair if first == "steed" else pair[::-1]),
        (_id(goblin), 5),
    ]
    [entry] = _placed(record)
    assert (entry["turn"], entry["immediately_after_creator"], entry["ridden"]) == (
        "shares_creator_count",
        False,
        False,
    )
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert (view.total, view.dc, view.outcome) == (None, None, None)


def test_an_unridden_steed_joins_on_its_creators_standing_count() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    dice = _dice()
    record = D20RulesSystemAdapter().resolve_roll(
        _ride(_join([steed], [steed, wizard, goblin]), (steed, False)),
        wizard, None, dice, False, _subjects(steed, goblin),
        _fight((wizard, 20), (goblin, 10)),
    )  # fmt: skip
    assert dice.calls == []
    event = record.encounter_event
    assert event is not None
    # The tie order puts it before its creator: a tie, so it goes there.
    assert [(str(p.subject.subject_id), p.total) for p in event.order] == [
        (_id(steed), 20),
        (_id(wizard), 20),
        (_id(goblin), 10),
    ]


@pytest.mark.parametrize(
    ("ridden", "kind", "text"),
    [
        (None, RefusalKind.INVALID_SELECTION, "is not stated"),
        (True, RefusalKind.UNSUPPORTED_CAPABILITY, "controlled mount movement"),
    ],
)
def test_a_steed_ridden_or_unstated_refuses_before_any_die(
    ridden: bool | None, kind: RefusalKind, text: str
) -> None:
    """Ridden, it is a controlled mount with no turn of its own, which is not
    executed; not stated, nothing is guessed. Start and join alike."""
    wizard, goblin = _attacker(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    calls = () if ridden is None else ((steed, ridden),)
    start = _ride(_start([wizard, goblin, steed]), *calls)
    detail = _refused(kind, wizard, start, goblin, steed)
    assert text in detail
    join = _ride(_join([steed], [wizard, steed, goblin]), *calls)
    refused = _join_refused(
        join, wizard, _fight((wizard, 20), (goblin, 10)), steed, goblin
    )
    assert (refused.kind, text in refused.detail) == (kind, True)


def test_conflicting_or_misplaced_riding_refuses_before_any_die() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    both = _ride(_start([wizard, goblin, steed]), (steed, False), (steed, True))
    detail = _refused(RefusalKind.INVALID_SELECTION, wizard, both, goblin, steed)
    assert "more than once" in detail
    twice = _ride(_start([wizard, goblin, steed]), (steed, False), (steed, False))
    detail = _refused(RefusalKind.INVALID_SELECTION, wizard, twice, goblin, steed)
    assert "more than once" in detail
    # A goblin is no steed, and a steed not arriving is not this entry's.
    on_goblin = _ride(_start([wizard, goblin, steed]), (steed, False), (goblin, False))
    detail = _refused(RefusalKind.INVALID_SELECTION, wizard, on_goblin, goblin, steed)
    assert "no arriving steed a spell made" in detail
    other = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    absent = _ride(_start([wizard, goblin]), (other, False))
    detail = _refused(RefusalKind.INVALID_SELECTION, wizard, absent, goblin, other)
    assert "no arriving steed a spell made" in detail


def test_an_incapacitated_creator_governs_over_a_ridden_steed() -> None:
    """Ridden and Incapacitated: the Incapacitated branch governs (C11), so
    it goes immediately after its creator, acting independently."""
    wizard, goblin = _incapacitated(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    dice = _dice(10, 10)
    record = _resolve(
        wizard,
        _ride(
            _start([wizard, goblin, steed], tie_order=[steed, goblin, wizard]),
            (steed, True),
        ),
        dice,
        goblin,
        steed,
    )
    order = [s for s, _ in _order(record)]
    assert order.index(_id(steed)) == order.index(_id(wizard)) + 1
    [entry] = _placed(record)
    assert (entry["immediately_after_creator"], entry["ridden"]) == (True, True)


@pytest.mark.parametrize("condition", ["incapacitated", "stunned", "unconscious"])
def test_an_incapacitated_creators_steed_takes_its_turn_immediately_after(
    condition: str,
) -> None:
    """Stunned and Unconscious give the Incapacitated condition too."""
    wizard, goblin = _incapacitated(condition), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    dice = _dice(10, 10)
    record = _resolve(
        wizard,
        _start([wizard, goblin, steed], tie_order=[steed, goblin, wizard]),
        dice,
        goblin,
        steed,
    )
    assert len(dice.calls) == 2
    order = _order(record)
    at = [s for s, _ in order].index(_id(wizard))
    assert order[at + 1] == (_id(steed), order[at][1])
    assert _placed(record)[0]["immediately_after_creator"] is True


# ---------------------------------------------------------------------------
# Joining a fight under way
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("template", "spell"),
    [*sorted(AFTER.items()), (STEED, "spells.find_steed")],
)
def test_a_join_places_it_on_the_standing_count_with_no_die(
    template: str, spell: str
) -> None:
    # Find Steed's steed joins while its creator has the Incapacitated
    # condition, its one recorded-enough case.
    wizard = _incapacitated() if template == STEED else _attacker()
    goblin, other = _creature(GOBLIN), _creature(GOBLIN)
    made = _summoned(template, spell, wizard.subject_id)
    document = _fight((goblin, 30), (wizard, 20), (other, 20))
    standing = [goblin, wizard, other]
    # The tie order puts it before the wizard: it goes behind its creator
    # whatever it says.
    ties = [goblin, made, wizard, other]
    dice = _dice()
    record = D20RulesSystemAdapter().resolve_roll(
        _join([made], ties),
        wizard,
        None,
        dice,
        False,
        _subjects(made),
        document,
    )
    assert dice.calls == [] and record.raw_rolls == () and record.expression == ""
    event = record.encounter_event
    assert event is not None and event.kind == "join"
    got = [(str(p.subject.subject_id), p.total) for p in event.order]
    them = [(str(r.subject_id), t) for r, t in zip(standing, (30, 20, 20), strict=True)]
    assert got == [them[0], them[1], (_id(made), 20), them[2]]
    after_join, _ = encounters.apply(document, event)
    assert after_join.encounter is not None
    assert [
        (str(e.subject.subject_id), e.total) for e in after_join.encounter.order
    ] == got


def _joined(
    actor: Any, arriving: Any, ties: list[Any], document: TurnCoordination, *read: Any
) -> list[tuple[str, int]]:
    dice = _dice(18)
    record = D20RulesSystemAdapter().resolve_roll(
        _join([arriving], ties), actor, None, dice, False,
        _subjects(arriving, *read), document,
    )  # fmt: skip
    assert dice.calls == ["1d20"]
    event = record.encounter_event
    assert event is not None and event.kind == "join"
    return [(str(p.subject.subject_id), p.total) for p in event.order]


def test_a_later_arrival_tied_with_the_creator_goes_after_its_creature() -> None:
    """Placed immediately after its creator's turn, the insect stays there:
    a reinforcement tied with the wizard, put between them by the tie order,
    goes after it. Put before the wizard, it goes before both."""
    wizard, goblin = _attacker(), _creature(GOBLIN)
    insect = _summoned(
        "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
    )
    document = _fight((wizard, 20), (insect, 20), (goblin, 10))
    new = _creature(GOBLIN)
    w, i, g, n = (_id(s) for s in (wizard, insect, goblin, new))
    between = _joined(wizard, new, [wizard, new, insect, goblin], document, insect)
    assert between == [(w, 20), (i, 20), (n, 20), (g, 10)]
    ahead = _joined(wizard, new, [new, wizard, insect, goblin], document, insect)
    assert ahead == [(n, 20), (w, 20), (i, 20), (g, 10)]


def test_an_ordinary_tie_still_follows_the_tie_order() -> None:
    """The same order with a goblin that rolled its 20 in place of the
    insect: nothing places it, so the tie order settles the tie as before."""
    wizard, goblin, other = _attacker(), _creature(GOBLIN), _creature(GOBLIN)
    document = _fight((wizard, 20), (other, 20), (goblin, 10))
    new = _creature(GOBLIN)
    w, o, g, n = (_id(s) for s in (wizard, other, goblin, new))
    got = _joined(wizard, new, [wizard, new, other, goblin], document, other)
    assert got == [(w, 20), (n, 20), (o, 20), (g, 10)]


def test_a_creature_whose_creator_has_left_keeps_the_ordinary_order() -> None:
    goblin = _creature(GOBLIN)
    insect = _summoned(
        "spells.giant_insect.giant_insect", "spells.giant_insect", uuid4()
    )
    document = _fight((insect, 20), (goblin, 10))
    new = _creature(GOBLIN)
    i, g, n = (_id(s) for s in (insect, goblin, new))
    got = _joined(_attacker(), new, [new, insect, goblin], document, insect)
    assert got == [(n, 20), (i, 20), (g, 10)]


def test_a_join_creator_outside_the_order_refuses_at_preflight() -> None:
    wizard = _attacker()
    made = _summoned("spells.giant_insect.giant_insect", "spells.giant_insect", uuid4())
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        encounters.prepare_start(_join([made], [wizard, made]), wizard, _subjects(made))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "is not in the Initiative order" in caught.value.detail


def _sustained(made: TurnCreature, instance: str) -> TurnCreature:
    summon = made.stored.state.summon
    assert summon is not None
    state = made.stored.state.model_copy(
        update={"summon": summon.model_copy(update={"effect_instance_id": instance})}
    )
    return dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=state)
    )


@pytest.mark.parametrize(
    ("held", "spell"),
    [
        (None, "spells.giant_insect"),  # concentration broken: the effect is gone
        ("other", "spells.giant_insect"),  # another effect, not this one
        ("insect-1", "spells.summon_dragon"),  # this id, but another spell's
    ],
)
def test_a_creature_whose_sustaining_effect_has_ended_refuses(
    held: str | None, spell: str
) -> None:
    """Its creator stands in the fight (a join: the creator rolls nothing)."""
    effects = (
        ()
        if held is None
        else (
            ActiveEffect(
                instance_id=held,
                source=GrantSource(record_key=spell, component_key="effect"),
                concentration=True,
            ),
        )
    )
    wizard = _attacker(active_effects=effects)
    made = _sustained(
        _summoned(
            "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
        ),
        "insect-1",
    )
    dice = _dice()
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _join([made], [wizard, made]),
            wizard,
            None,
            dice,
            False,
            _subjects(made),
            _fight((wizard, 20)),
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "sustained by effect insect-1" in caught.value.detail
    assert "no longer has" in caught.value.detail
    assert dice.calls == []


def test_a_creature_whose_sustaining_effect_holds_joins_behind_its_creator() -> None:
    held = ActiveEffect(
        instance_id="insect-1",
        source=GrantSource(record_key="spells.giant_insect", component_key="effect"),
        concentration=True,
    )
    wizard = _attacker(active_effects=(held,))
    made = _sustained(
        _summoned(
            "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
        ),
        "insect-1",
    )
    dice = _dice()
    record = D20RulesSystemAdapter().resolve_roll(
        _join([made], [made, wizard]), wizard, None, dice, False,
        _subjects(made), _fight((wizard, 20)),
    )  # fmt: skip
    assert dice.calls == []
    event = record.encounter_event
    assert event is not None
    assert [(str(p.subject.subject_id), p.total) for p in event.order] == [
        (_id(wizard), 20),
        (_id(made), 20),
    ]
    # Limit, not this module's: a creator holding the spell's active effect
    # cannot roll Initiative yet; the check refuses the unexecuted
    # contributor (checks.py), so such a creature enters only by a join.
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, made]), made
    )
    assert "active effect spells.giant_insect" in detail


def test_an_item_creature_recorded_under_another_component_refuses() -> None:
    """The figurine's placement sits on its own entry: an origin naming a
    component that states none is not read as if it named the right one."""
    wizard = _attacker()
    made = _summoned(
        "magic_items.figurine_of_wondrous_power.giant_fly",
        "magic_items.figurine_of_wondrous_power",
        wizard.subject_id,
        "effect",
    )
    detail = _refused(
        RefusalKind.INVALID_SELECTION, wizard, _start([wizard, made]), made
    )
    assert "states no turn placement" in detail


# ---------------------------------------------------------------------------
# Refused before any die
# ---------------------------------------------------------------------------


def test_a_dismissed_spell_creature_refuses() -> None:
    wizard = _attacker()
    made = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    assert made.stored.state.summon is not None
    state = made.stored.state.model_copy(
        update={
            "summon": made.stored.state.summon.model_copy(
                update={"dismissed_marker": "dismissed-1"}
            )
        }
    )
    gone = dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=state)
    )
    detail = _refused(
        RefusalKind.INVALID_SELECTION, wizard, _start([wizard, gone]), gone
    )
    assert "records its dismissal" in detail


def test_a_spell_creature_with_no_recorded_creator_refuses() -> None:
    wizard = _attacker()
    made = _summoned(STEED, "spells.find_steed", None)
    detail = _refused(RefusalKind.MISSING_STATE, wizard, _start([wizard, made]), made)
    assert "records no creator" in detail


def test_a_creator_outside_the_fight_refuses() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    made = _summoned("spells.giant_insect.giant_insect", "spells.giant_insect", uuid4())
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        wizard,
        _start([wizard, goblin, made]),
        goblin,
        made,
    )
    assert "enters the fight with it" in detail
    # Joining, the creator is neither arriving nor in the order: refused
    # before any die as well.
    dice = _dice()
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _join([made], [wizard, made]),
            wizard,
            None,
            dice,
            False,
            _subjects(made),
            _fight((wizard, 20)),
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "is not in the Initiative order" in caught.value.detail
    assert dice.calls == []


def test_a_creator_that_is_itself_placed_refuses() -> None:
    wizard = _incapacitated()
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    insect = _summoned(
        "spells.giant_insect.giant_insect", "spells.giant_insect", steed.subject_id
    )
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        wizard,
        _start([wizard, steed, insect]),
        steed,
        insect,
    )
    assert "is itself placed" in detail


def test_a_steed_whose_standing_creator_was_not_read_refuses() -> None:
    """Find Steed's placement turns on its creator's Incapacitated
    condition: a creature creator standing in the order is not read."""
    wizard, mage = _attacker(), _creature(ARCHMAGE)
    steed = _summoned(STEED, "spells.find_steed", mage.subject_id)
    dice = _dice()
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _join([steed], [mage, wizard, steed]),
            wizard,
            None,
            dice,
            False,
            _subjects(steed),
            _fight((mage, 20), (wizard, 10)),
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "was not read" in caught.value.detail
    assert dice.calls == []


@pytest.mark.parametrize(
    ("template", "source", "turn"),
    [
        # An item's creature: its activation is not established here.
        (
            "magic_items.figurine_of_wondrous_power.giant_fly",
            "magic_items.figurine_of_wondrous_power",
            "after_creator",
        ),
        # A spell whose creature is not a stat block it prints.
        ("animals.wolf", "spells.true_polymorph", "after_creator"),
        # A placement not executed: the Simulacrum acts on its creator's turn.
        ("monsters.mages.archmage", "spells.simulacrum", "on_creator_turn"),
        # Not the spell's own creature.
        ("animals.wolf", "spells.giant_insect", "after_creator"),
    ],
)
def test_every_other_recorded_placement_still_refuses(
    template: str, source: str, turn: str
) -> None:
    wizard = _attacker()
    # Each fact sits on its creating component: a spell's ``effect``, an
    # item's own entry.
    component = "effect" if source.startswith("spells.") else source.split(".")[-1]
    made = _summoned(template, source, wizard.subject_id, component)
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, made]), made
    )
    assert f"was created by {source}, which places its turn ({turn})" in detail


def test_a_familiar_still_rolls_its_own_initiative() -> None:
    wizard = _attacker()
    familiar = _summoned("animals.owl", "spells.find_familiar", wizard.subject_id)
    dice = _dice(10, 10)
    record = _resolve(wizard, _start([wizard, familiar]), dice, familiar)
    assert dice.calls == ["1d20", "1d20"]
    assert "placed" not in json.loads(record.modifiers_json)


def test_the_preflight_reads_the_same_placement_and_stops_no_rest_for_it() -> None:
    """``preview_effects`` prepares the same entry: the placed creature is
    no roller, so rolling Initiative stops nothing of its own."""
    wizard = _attacker()
    made = _summoned(
        "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
    )
    prepared = encounters.prepare_start(_start([wizard, made]), wizard, _subjects(made))
    assert [g.members for g in prepared.groups] == [
        (encounters.SubjectRef(kind="character", subject_id=wizard.subject_id),)
    ]
    assert [p.member.subject_id for p in prepared.placed] == [made.subject_id]
    effects = D20RulesSystemAdapter().preview_effects(
        _start([wizard, made]), wizard, _subjects(made), TurnCoordination()
    )
    assert all(_id(made) not in str(e) for e in effects)


# ---------------------------------------------------------------------------
# A steed already in the fight: each of its turns
# ---------------------------------------------------------------------------


def _turn(
    subject: Any, *calls: tuple[Any, bool], operation: str = "begin_turn"
) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation=operation,
        subject=_sref(subject),
        riding=tuple(SteedRiding(steed=_sref(s), ridden=r) for s, r in calls),
    )


def _begin(actor: Any, proposal: RollProposal, *read: Any) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal, actor, None, _dice(), False, _subjects(*read)
    )


def _begin_refused(actor: Any, proposal: RollProposal, *read: Any) -> Any:
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        _begin(actor, proposal, *read)
    # The preflight refuses it the same way, before the Turn runs.
    with pytest.raises(encounters.AdjudicationRefusal) as again:
        D20RulesSystemAdapter().require_supported(proposal, actor, _subjects(*read))
    assert (again.value.kind, again.value.detail) == (
        caught.value.kind,
        caught.value.detail,
    )
    return caught.value


def test_an_unridden_steeds_turn_begins_with_its_basis_kept() -> None:
    wizard = _attacker()
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    record = _begin(wizard, _turn(steed, (steed, False)), steed)
    assert record.turn_edge is not None and record.turn_edge.kind == "begin"
    assert json.loads(record.modifiers_json)["steed"] == {
        "source": "spells.find_steed",
        "creator": _id(wizard),
        "creator_incapacitated": False,
        "ridden": False,
    }


@pytest.mark.parametrize(
    ("ridden", "kind", "text"),
    [
        # Mounted since it entered: a controlled mount has no turn of its own.
        (True, RefusalKind.UNSUPPORTED_CAPABILITY, "controlled mount movement"),
        # Its creator recovered, and nobody says whether it is ridden now.
        (None, RefusalKind.INVALID_SELECTION, "is not stated"),
    ],
)
def test_a_steed_mounted_or_unstated_gets_no_turn(
    ridden: bool | None, kind: RefusalKind, text: str
) -> None:
    wizard = _attacker()
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    proposal = _turn(steed) if ridden is None else _turn(steed, (steed, ridden))
    refused = _begin_refused(wizard, proposal, steed)
    assert refused.kind is kind and text in refused.detail


def test_an_incapacitated_creators_steed_acts_with_no_riding_named() -> None:
    wizard = _incapacitated()
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    record = _begin(wizard, _turn(steed), steed)
    basis = json.loads(record.modifiers_json)["steed"]
    assert (basis["creator_incapacitated"], basis["ridden"]) == (True, None)


def test_a_steeds_turn_refuses_when_its_creature_creator_was_not_read() -> None:
    wizard, mage = _attacker(), _creature(ARCHMAGE)
    steed = _summoned(STEED, "spells.find_steed", mage.subject_id)
    refused = _begin_refused(wizard, _turn(steed, (steed, False)), steed)
    assert refused.kind is RefusalKind.MISSING_STATE
    assert "was not read" in refused.detail
    # Read with the Turn (the service reads it for the steed's begin_turn).
    record = _begin(wizard, _turn(steed, (steed, False)), steed, mage)
    assert json.loads(record.modifiers_json)["steed"]["creator"] == _id(mage)


def test_riding_off_a_steeds_own_begin_turn_refuses() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    other = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    for proposal, read in (
        (_turn(goblin, (goblin, False)), (goblin,)),
        (_turn(steed, (other, False)), (steed, other)),
        (_turn(steed, (steed, False), (steed, False)), (steed,)),
    ):
        refused = _begin_refused(wizard, proposal, *read)
        assert refused.kind is RefusalKind.INVALID_SELECTION
    with pytest.raises(encounters.AdjudicationRefusal) as caught:
        _begin(wizard, _turn(steed, (steed, False), operation="end_turn"), steed)
    assert "only for begin_turn" in caught.value.detail


@pytest.mark.parametrize("incapacitated", [False, True])
def test_a_standing_steed_stays_behind_only_an_incapacitated_creator(
    incapacitated: bool,
) -> None:
    """A goblin joins tied with the wizard, and the tie order puts it between
    the wizard and its steed. The steed tied on the count (D2 a) is the tie
    order's; one placed after its Incapacitated creator stays there."""
    wizard = _incapacitated() if incapacitated else _attacker()
    goblin = _creature(GOBLIN)
    steed = _summoned(STEED, "spells.find_steed", wizard.subject_id)
    document = _fight((wizard, 20), (steed, 20), (goblin, 10))
    new = _creature(GOBLIN)
    w, s, g, n = (_id(x) for x in (wizard, steed, goblin, new))
    got = _joined(wizard, new, [wizard, new, steed, goblin], document, steed)
    assert got == (
        [(w, 20), (s, 20), (n, 20), (g, 10)]
        if incapacitated
        else [(w, 20), (n, 20), (s, 20), (g, 10)]
    )
