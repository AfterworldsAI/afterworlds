"""A Sphinx of Wonder's Burst of Ingenuity (CRD Issue 15d, #231 M1 AC1,
:mod:`afterworlds.pipeline.rpg.burst`).

*"Trigger: The sphinx or another creature within 30 feet makes an ability
check or a saving throw. Response: The sphinx adds 2 to the roll."*
(``monsters-A-Z.md``:15976, 2/Day). Most cases run the pass with sequences
off, where no decision can be asked, so a roll the sphinx can answer is
refused before any die; every roll it cannot answer runs unchanged. The last
section runs it as production does (sequences on): the selected C27 binding
types Burst, so the GameMaster decides after the die. Delivered through the
adjudication service, with the sphinx found only by the story's template
reader unless a case says so.
"""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureEntryUsageFact,
    EntrySection,
    UsageKind,
)
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import (
    CreaturePresence,
    GrantSource,
    SummonOrigin,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import burst
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_encounters import _fight, _join, _start
from tests.pipeline.rpg.test_prose_holds import (
    _caught,
    _dead,
    _mob,
    _roster,
    _stating,
    _turn_edge,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_shared_damage import _fighter, _play, _swing
from tests.pipeline.rpg.test_weapon_attacks import _proposal

SPHINX = burst.SPHINX_OF_WONDER
_COUNTER = f"{SPHINX}/{burst.ENTRY}"
#: Words that would disclose the holder or its trait to the player (a
#: refusal's detail reaches the Turn's error summary).
_DISCLOSING = ("sphinx", "burst", "ingenuity", "wonder", "30 feet", "adds 2")

CLIMB = RollProposal(
    check_label="Athletics Check",
    subsystem_tag="climb",
    visibility=RollVisibility.SHOWN,
    operation="fixed_dc_check",
    check_identity="glossary.climbing/difficult_climb",
)


def _sphinx(spent: int | None = None, **kw: Any) -> Any:
    """A Sphinx of Wonder; *spent*: Burst uses recorded spent of 2 (``None``:
    no counters recorded, so a use may be left)."""
    if spent is not None:
        kw["spent"] = {_COUNTER: [spent, 2]}
    return _mob(SPHINX, hp=24, **kw)


def _familiar(owner: TurnCharacter, presence: CreaturePresence) -> Any:
    """A Find Familiar Sphinx of Wonder (its special form names the same
    record), recorded at *presence*."""
    sphinx = _sphinx(spent=0)
    state = sphinx.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key="spells.find_familiar"),
                summoner_subject=owner.subject_id,
            ),
            "presence": presence,
        }
    )
    return dataclasses.replace(
        sphinx, stored=dataclasses.replace(sphinx.stored, state=state)
    )


def _undisclosed(refusal: AdjudicationRefusal, *holders: Any) -> None:
    for holder in holders:
        assert str(holder.subject_id) not in refusal.detail, refusal.detail
    lowered = refusal.detail.lower()
    for word in _DISCLOSING:
        assert word not in lowered, refusal.detail


def _held(call: Any, kind: RefusalKind, *holders: Any) -> AdjudicationRefusal:
    refusal = _caught(call)
    assert refusal.kind is kind, refusal
    _undisclosed(refusal, *holders)
    if kind is RefusalKind.UNSUPPORTED_CAPABILITY:  # this hold, no other
        assert refusal.detail == burst._HELD, refusal  # noqa: SLF001
    return refusal


# ---------------------------------------------------------------------------
# Authority: the source, the bound fact and the one record holding it
# ---------------------------------------------------------------------------


def test_the_source_prints_the_trigger_and_response() -> None:
    from afterworlds.pipeline.rpg.srd_inventory import REPO_ROOT

    lines = (
        (REPO_ROOT / "docs/sources/community/dnd-5e-srd-markdown/monsters-A-Z.md")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    line = lines[15976 - 1]
    assert line.startswith("**_Burst of Ingenuity (2/Day)._**")
    assert "The sphinx or another creature within 30 feet makes an ability" in line
    assert "The sphinx adds 2 to the roll." in line


def test_the_bound_index_types_the_2_per_day_on_one_record_only() -> None:
    """The key check: every record carrying a Burst of Ingenuity usage fact,
    and every record any option points at as a Sphinx of Wonder form, is the
    one :data:`burst.TEMPLATES` names."""
    index = selected_index()
    holders, facts = set(), []
    for key in index.records:
        for fact in facts_of(index, key):
            if isinstance(fact, CreatureEntryUsageFact) and fact.entry == burst.ENTRY:
                holders.add(key)
                facts.append(fact)
    assert holders == set(burst.TEMPLATES)
    # The selected C27 artifact: every record key or reference target naming
    # a Sphinx of Wonder, Find Familiar's "Special form" (so Pact of the
    # Chain's familiar) included, is this one record.
    from afterworlds.pipeline.rpg.srd_inventory import REPO_ROOT

    oracle = REPO_ROOT / (
        "src/afterworlds/ingestion/mechanical/oracles/"
        "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
    )
    text = oracle.read_text(encoding="utf-8")
    pattern = r'"(?:record_key|target_record_key)": "([^"]*sphinx_of_wonder[^"]*)"'
    pointed = set(re.findall(pattern, text))
    assert pointed == set(burst.TEMPLATES)
    assert re.search(
        r'"alternative_label": "Special form: Sphinx of Wonder",[^}]*'
        r'"target_record_key": "monsters\.sphinxes\.sphinx_of_wonder"',
        text,
    )
    [fact] = facts
    assert (fact.kind, fact.uses, fact.section) == (
        UsageKind.PER_DAY,
        2,
        EntrySection.REACTION,
    )


# ---------------------------------------------------------------------------
# The acting character's check, beside a sphinx the Turn never names
# ---------------------------------------------------------------------------


def test_a_check_beside_a_stored_sphinx_is_asked_held_or_rolled() -> None:
    fighter, sphinx = _fighter(), _sphinx()
    asked = _held(
        lambda: _play(fighter, [CLIMB], stored=(sphinx,)),
        RefusalKind.MISSING_STATE,
        sphinx,
    )
    assert "auras_in_range" in asked.detail
    _held(
        lambda: _play(fighter, [_stating(CLIMB, sphinx)], stored=(sphinx,)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    # Stated empty: no roller is within 30 feet, so the check rolls.
    assert _play(fighter, [_stating(CLIMB)], stored=(sphinx,)).roll.called


@pytest.mark.parametrize(
    ("sphinx", "rolls"),
    [
        (lambda: _sphinx(spent=2), True),  # both uses spent
        (lambda: _sphinx(spent=1), False),  # one left: asked
        (lambda: _sphinx(spent=0), False),
        (lambda: _sphinx(), False),  # counters unrecorded: a use may be left
        (lambda: _dead(_sphinx()), True),
        (lambda: _sphinx(conditions=["incapacitated"]), True),  # no Reactions
        (lambda: _sphinx(conditions=["stunned"]), True),
        (lambda: _sphinx(conditions=["prone"]), False),  # can still react
    ],
    ids=[
        "spent",
        "one_left",
        "none_spent",
        "unrecorded",
        "dead",
        "incapacitated",
        "stunned",
        "prone",
    ],
)
def test_a_sphinx_that_cannot_answer_lets_the_check_roll(
    sphinx: Any, rolls: bool
) -> None:
    fighter, holder = _fighter(), sphinx()
    if rolls:
        assert _play(fighter, [CLIMB], stored=(holder,)).roll.called
    else:
        _held(
            lambda: _play(fighter, [CLIMB], stored=(holder,)),
            RefusalKind.MISSING_STATE,
            holder,
        )


@pytest.mark.parametrize(
    ("presence", "rolls"),
    [
        (CreaturePresence.PRESENT, False),
        (CreaturePresence.POCKET_DIMENSION, True),  # dismissed: in no 30 feet
        (CreaturePresence.GONE, True),
    ],
)
def test_a_familiar_sphinx_answers_only_while_present(
    presence: CreaturePresence, rolls: bool
) -> None:
    """Pact of the Chain / Find Familiar's special form: the same record."""
    fighter = _fighter()
    familiar = _familiar(fighter, presence)
    if rolls:
        assert _play(fighter, [CLIMB], stored=(familiar,)).roll.called
        return
    _held(
        lambda: _play(fighter, [_stating(CLIMB, familiar)], stored=(familiar,)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        familiar,
    )


def test_an_attack_and_its_damage_beside_a_sphinx_ask_nothing() -> None:
    """Neither an attack roll nor damage is a check or save."""
    fighter, sphinx = _fighter(), _sphinx()
    victim = _mob("animals.wolf", hp=40)
    assert _play(fighter, [_swing(victim)], victim, stored=(sphinx,)).roll.called


def test_dropping_the_template_lets_the_check_roll_silently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without the table entry, the check a GameMaster
    says the sphinx is beside rolls unchanged, the wrong answer this guards."""
    fighter, sphinx = _fighter(), _sphinx()
    stated = _stating(CLIMB, sphinx)
    with pytest.raises(AdjudicationRefusal):
        _play(fighter, [stated], stored=(sphinx,))
    monkeypatch.setattr(burst, "TEMPLATES", frozenset())
    assert _play(fighter, [stated], stored=(sphinx,)).roll.called


def test_an_unreadable_story_creature_fails_closed_unnamed() -> None:
    fighter = _fighter()

    def broken(_story: Any, _keys: Any) -> list[Any]:
        raise ValueError("bound under a non-current binding")

    _held(
        lambda: _play(fighter, [_stating(CLIMB)], loader=broken),
        RefusalKind.MISSING_STATE,
    )


# ---------------------------------------------------------------------------
# Saves: the sphinx's own, and a bystander's
# ---------------------------------------------------------------------------


def test_the_sphinxs_own_save_is_held_whatever_the_range() -> None:
    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    breath = _stating(_breath(dragon, sphinx))  # stated empty: no one near
    _held(
        lambda: _play(fighter, [breath], dragon, sphinx),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    spent = _sphinx(spent=2)
    assert _play(fighter, [_breath(dragon, spent)], dragon, spent).roll.called


def test_a_forced_save_beside_a_stored_sphinx_is_asked_held_or_rolled() -> None:
    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolf = _mob("animals.wolf", hp=40)
    breath = _breath(dragon, wolf)

    def run(proposal: RollProposal) -> Any:
        return _play(fighter, [proposal], dragon, wolf, stored=(sphinx,))

    _held(lambda: run(breath), RefusalKind.MISSING_STATE, sphinx)
    _held(
        lambda: run(_stating(breath, sphinx)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    assert run(_stating(breath)).roll.called


def test_a_named_spent_sphinx_beside_a_paladin_is_no_unknown_aura_holder() -> None:
    """One ``auras_in_range`` serves the save auras and the sphinx: a sphinx
    that cannot answer, named beside an executed Aura of Protection, is no
    "holds no such aura" refusal; with a use left, it holds."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_creature_attacks import _medium_wizard, _ref
    from tests.pipeline.rpg.test_prose_holds import _low_dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import complete_character, real_index

    index = real_index()
    paladin = srd_character(
        complete_character(index, "classes.paladin", 6), index=index
    )

    def run(sphinx: Any, named: bool = True) -> Any:
        dragon, wizard = _wyrmling(), _medium_wizard()
        breath = _breath(dragon, wizard)
        assert breath.creature_save_effect is not None
        stated = (_ref(paladin), _ref(sphinx)) if named else (_ref(paladin),)
        breath = breath.model_copy(
            update={
                "creature_save_effect": breath.creature_save_effect.model_copy(
                    update={"auras_in_range": stated}
                )
            }
        )
        dice = _low_dice()
        RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, _r: dragon,
            coordination_loader=actor_turn(dragon),
            aura_loader=lambda _story: [paladin, wizard],
            template_loader=lambda _story, _keys: [sphinx],
        ).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            dice,
            provider=_FakeProvider([breath.model_dump(mode="json", exclude_none=True)]),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )
        return dice

    assert run(_sphinx(spent=2)).roll.called
    refusal = _held(lambda: run(_sphinx(spent=0)), RefusalKind.UNSUPPORTED_CAPABILITY)
    assert "holds no such aura" not in refusal.detail
    # Residual witness: the stated list is the GameMaster's spatial fact. One
    # naming the Paladin and not the able sphinx says it is out of range, and
    # the save rolls (no map is read at preflight to contradict it).
    assert run(_sphinx(spent=0), named=False).roll.called


def test_a_multi_target_save_beside_a_sphinx_is_asked_held_or_rolled() -> None:
    """Two wolves in one breath beside a stored sphinx: one range question
    for the operation; named in the one list, refused as ambiguous; stated
    per roller, held (no decision route); stated empty, both saves roll.
    The sphinx among the targets beside a wolf: its range to the wolf is
    asked, never widened to every save; stated empty, its own save holds."""
    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    breath = _breath(dragon, *wolves)

    def run(proposal: RollProposal) -> Any:
        return _play(fighter, [proposal], dragon, *wolves, stored=(sphinx,))

    asked = _held(lambda: run(breath), RefusalKind.MISSING_STATE, sphinx)
    assert asked.detail == burst._ASKED  # noqa: SLF001
    ambiguous = _held(
        lambda: run(_stating(breath, sphinx)), RefusalKind.INVALID_SELECTION, sphinx
    )
    assert "reaction_coverage" in ambiguous.detail
    _held(
        lambda: run(_covering(_stating(breath), (sphinx, wolves[:1]))),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    d20s = [c.args[0] for c in run(_stating(breath)).roll.call_args_list]
    assert d20s.count("1d20") == 2, d20s  # each wolf's save
    # The sphinx caught in the same breath: its range to the wolf is asked;
    # stated empty, its own save is held.
    caught = _breath(dragon, wolves[0], sphinx)
    for proposal, kind in (
        (caught, RefusalKind.MISSING_STATE),
        (_stating(caught), RefusalKind.UNSUPPORTED_CAPABILITY),
    ):
        _held(
            lambda p=proposal: _play(  # type: ignore[misc]
                fighter, [p], dragon, wolves[0], sphinx
            ),
            kind,
            sphinx,
        )


def test_aura_coverage_alone_still_asks_the_sphinxs_range() -> None:
    """An area effect may state a Paladin's aura per target in
    ``aura_coverage`` with ``auras_in_range`` left out (the ally path
    accepts that). The sphinx's range is still asked, never assumed; a
    creature cannot be named in ``aura_coverage`` (``auras.coverage``
    refuses it), so it is never stated there."""
    from afterworlds.models.rpg import AuraCoverage, SubjectRef
    from afterworlds.pipeline.rpg import auras

    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    breath = _breath(dragon, *wolves)
    assert breath.creature_save_effect is not None

    def ref(subject: Any) -> SubjectRef:
        kind = "character" if isinstance(subject, TurnCharacter) else "creature"
        return SubjectRef(kind=kind, subject_id=subject.subject_id)

    covered = breath.model_copy(
        update={
            "creature_save_effect": breath.creature_save_effect.model_copy(
                update={
                    "aura_coverage": (
                        AuraCoverage(holder=ref(fighter), covers=(ref(wolves[0]),)),
                    )
                }
            )
        }
    )
    asked = _held(
        lambda: _play(fighter, [covered], dragon, *wolves, stored=(sphinx,)),
        RefusalKind.MISSING_STATE,
        sphinx,
    )
    assert asked.detail == burst._ASKED  # noqa: SLF001
    on_sphinx = breath.creature_save_effect.model_copy(
        update={
            "aura_coverage": (
                AuraCoverage(holder=ref(sphinx), covers=(ref(wolves[0]),)),
            )
        }
    )
    with pytest.raises(AdjudicationRefusal) as refused:
        auras.coverage(breath.model_copy(update={"creature_save_effect": on_sphinx}))
    assert refused.value.kind is RefusalKind.INVALID_SELECTION


# ---------------------------------------------------------------------------
# Reactions in an encounter, on the document each operation reads
# ---------------------------------------------------------------------------


def _spent_reaction(document: TurnCoordination, subject: Any) -> TurnCoordination:
    spent, _ = coordination.take_reaction(document, reference(subject))
    return spent


def test_a_spent_reaction_lets_the_save_roll_until_the_sphinx_regains_it() -> None:
    """The sphinx took its Reaction this round: the dragon's breath, on the
    turn document the breath reads, rolls. Unspent, the same breath holds.
    Its own turn's start gives the Reaction back (a delivered Turn begins one
    actor turn, so that read is shown on the document)."""
    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolf = _mob("animals.wolf", hp=40)
    breath = _stating(_breath(dragon, wolf), sphinx)
    roster = _roster(fighter, dragon, sphinx, wolf, begun=fighter)
    turn = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", dragon), breath]

    spent = _spent_reaction(roster, sphinx)
    assert _play(
        fighter, turn, dragon, wolf, stored=(sphinx,), document=spent
    ).roll.called
    _held(
        lambda: _play(fighter, turn, dragon, wolf, stored=(sphinx,), document=roster),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    # Through the service: the sphinx's own turn begins earlier in the Turn,
    # so the check after it reads the regained Reaction and is held; after
    # another creature's turn begins instead, it is still spent and rolls.
    climb = _stating(CLIMB, sphinx)
    regaining = _spent_reaction(_roster(fighter, sphinx, dragon, begun=fighter), sphinx)
    regained = [
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", sphinx),
        climb,
    ]
    _held(
        lambda: _play(fighter, regained, dragon, stored=(sphinx,), document=regaining),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    still = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", dragon), climb]
    assert _play(
        fighter, still, dragon, wolf, stored=(sphinx,), document=spent
    ).roll.called
    assert not burst.answers(sphinx, spent, edges=True)
    waiting = _spent_reaction(_roster(sphinx, fighter), sphinx)  # sphinx next
    assert not burst.answers(sphinx, waiting, edges=True)
    begun, _ = coordination.apply_edge(
        waiting, "begin", reference(sphinx), begun_this_turn=False
    )
    assert burst.answers(sphinx, begun, edges=True)


def test_a_down_sphinx_that_its_own_turn_can_wake_is_read_as_able() -> None:
    """A Sphinx at 0 Hit Points under character treatment is Unconscious: a
    check beside it rolls. When its turn begins earlier in the same Turn, its
    death save can wake it (a natural 20), so the later check is held."""
    fighter = _fighter()
    down = _sphinx(spent=0, down=True, treatment="character")
    climb = _stating(CLIMB, down)
    assert _play(fighter, [climb], stored=(down,)).roll.called
    roster = _roster(fighter, down, begun=fighter)
    waking = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", down), climb]
    _held(
        lambda: _play(fighter, waking, down, document=roster),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        down,
    )


def test_the_story_sphinx_is_a_read_subject_of_the_prepared_turn() -> None:
    """Replay: the story's sphinx is read like any subject, so its revision is
    rechecked at commit and a resumed Turn reads it again."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    fighter, sphinx = _fighter(), _sphinx(spent=0)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        coordination_loader=actor_turn(fighter),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, _keys: [sphinx],
    )
    turn = [_stating(CLIMB)]
    first = service.prepare_turn(_STORY_ID, fighter, turn)
    again = service.prepare_turn(_STORY_ID, fighter, turn)
    key = ("creature", str(sphinx.subject_id))
    assert first.subjects[key] is sphinx and again.subjects[key] is sphinx
    assert f"creature:{sphinx.subject_id}" in first.reads()["subjects"]
    assert first.reads() == again.reads()


def test_the_services_fall_check_reads_the_story_sphinx() -> None:
    """``fall_auras``' tail: the story reader's sphinx within 30 feet of the
    landed mover refuses its save; a reader that cannot read fails closed."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    fighter, sphinx = _fighter(), _sphinx(spent=0)
    tokens = (
        _token(f"character:{fighter.sheet_id}", (0, 0)),
        _token(f"creature:{sphinx.subject_id}", (3, 3)),
    )

    def service(loader: Any) -> Any:
        return RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            aura_loader=lambda _story: [],
            template_loader=loader,
        )

    _held(
        lambda: service(lambda _s, _k: [sphinx]).fall_auras(uuid4(), fighter, tokens),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    service(lambda _s, _k: []).fall_auras(uuid4(), fighter, tokens)

    def broken(_story: Any, _keys: Any) -> list[Any]:
        raise ValueError("unreadable")

    _held(
        lambda: service(broken).fall_auras(uuid4(), fighter, tokens),
        RefusalKind.MISSING_STATE,
    )


# ---------------------------------------------------------------------------
# Initiative, at both doors
# ---------------------------------------------------------------------------


def test_a_newcomer_sphinx_entering_combat_holds_its_initiative() -> None:
    """A Sphinx with no instance yet (a newcomer the GameMaster names by its
    stat block) enters with its uses recorded unspent: its own Initiative is
    held. A newcomer wolf beside no sphinx rolls."""
    from afterworlds.models.rpg import EncounterSelection, SubjectRef
    from tests.pipeline.rpg.test_encounters import _newcomer

    fighter = _fighter()

    def start(template: str) -> RollProposal:
        new = _newcomer(template)
        hero = SubjectRef(kind="character", subject_id=fighter.subject_id)
        return _start([fighter]).model_copy(
            update={
                "encounter": EncounterSelection(
                    combatants=(hero, new.subject),
                    tie_order=(hero, new.subject),
                    newcomers=(new,),
                )
            }
        )

    # Beside the Fighter's roll its range is asked first (per roller).
    _held(
        lambda: _play(fighter, [start(SPHINX)], document=TurnCoordination()),
        RefusalKind.MISSING_STATE,
    )
    _held(
        lambda: _play(fighter, [_stating(start(SPHINX))], document=TurnCoordination()),
        RefusalKind.UNSUPPORTED_CAPABILITY,
    )
    wolf = start("animals.wolf")
    assert _play(fighter, [wolf], document=TurnCoordination()).roll.called


def test_a_sphinx_entering_combat_holds_its_own_initiative() -> None:
    """Sequences off, no decision can be asked: once its range to the
    Fighter's roll is stated, the sphinx's own Initiative is held."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    _held(
        lambda: _play(
            fighter,
            [_stating(_start([fighter, sphinx]))],
            sphinx,
            document=TurnCoordination(),
        ),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    spent = _sphinx(spent=2)
    started = _play(
        fighter, [_start([fighter, spent])], spent, document=TurnCoordination()
    )
    assert started.roll.call_count == 2  # the fighter's and the sphinx's


def test_a_nonparticipating_sphinx_is_asked_about_at_combat_start() -> None:
    """The bystander case: the sphinx is in the story, not in the fight."""
    fighter, sphinx, wolf = _fighter(), _sphinx(spent=0), _mob("animals.wolf")
    start = _start([fighter, wolf])

    def run(proposal: RollProposal) -> Any:
        return _play(
            fighter, [proposal], wolf, stored=(sphinx,), document=TurnCoordination()
        )

    from afterworlds.models.rpg import ReactionCoverage
    from tests.pipeline.rpg.test_creature_attacks import _ref

    _held(lambda: run(start), RefusalKind.MISSING_STATE, sphinx)
    # One naming for two rollers is ambiguous; per roller it is the hold.
    _held(lambda: run(_stating(start, sphinx)), RefusalKind.INVALID_SELECTION, sphinx)
    near_wolf = _stating(start).model_copy(
        update={
            "reaction_coverage": (
                ReactionCoverage(holder=_ref(sphinx), rollers=(_ref(wolf),)),
            )
        }
    )
    _held(lambda: run(near_wolf), RefusalKind.UNSUPPORTED_CAPABILITY, sphinx)
    assert run(_stating(start)).roll.called
    # The same bystander with both uses spent asks nothing.
    spent = _sphinx(spent=2)
    assert _play(
        fighter, [start], wolf, stored=(spent,), document=TurnCoordination()
    ).roll.called


def test_a_sphinx_joining_a_fight_holds_its_initiative() -> None:
    fighter, wolf, sphinx = _fighter(), _mob("animals.wolf"), _sphinx(spent=0)
    under_way = _fight((fighter, 20), (wolf, 10))  # joined at a round's start
    join = _join([sphinx], [fighter, wolf, sphinx])
    _held(
        lambda: _play(fighter, [join], wolf, sphinx, document=under_way),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    # A wolf joining beside a stored sphinx: its range is asked.
    other = _mob("animals.wolf")
    joining = _join([other], [fighter, wolf, other])
    _held(
        lambda: _play(
            fighter, [joining], wolf, other, stored=(sphinx,), document=under_way
        ),
        RefusalKind.MISSING_STATE,
        sphinx,
    )


# ---------------------------------------------------------------------------
# Rollers of other operations, and a fall's save
# ---------------------------------------------------------------------------


def test_a_contest_names_both_rollers() -> None:
    fighter, wolf = _fighter(), _mob("animals.wolf")
    contest = RollProposal.model_validate(
        {
            "check_label": "Grapple contest",
            "subsystem_tag": "contest",
            "visibility": "shown",
            "operation": "contest",
            "contest": {
                "initiator": {
                    "subject": {
                        "kind": "character",
                        "subject_id": str(fighter.subject_id),
                    },
                    "ability": "strength",
                },
                "resister": {
                    "subject": {"kind": "creature", "subject_id": str(wolf.subject_id)},
                    "ability": "dexterity",
                },
                "stakes": "the wolf breaks free",
            },
        }
    )
    assert burst.rollers(contest, fighter, {}, ()) == {
        ("character", str(fighter.subject_id)),
        ("creature", str(wolf.subject_id)),
    }
    # An attack roll names none.
    assert burst.rollers(_proposal(wolf, fighter.items[0]), fighter, {}, ()) == set()


def _token(ref: str, square: tuple[int, int] | None) -> Token:
    return Token(
        token_id=str(uuid4()), glyph="x", ref=ref, side="neutral", square=square
    )


@pytest.mark.parametrize(
    ("sphinx_square", "outcome"),
    [
        ((6, 0), RefusalKind.UNSUPPORTED_CAPABILITY),  # 30 feet: within
        ((7, 0), None),  # 35 feet
        (None, RefusalKind.MISSING_STATE),  # placed only coarsely
        ("absent", None),  # not on the mover's map
    ],
)
def test_a_falls_save_reads_the_map(sphinx_square: Any, outcome: Any) -> None:
    fighter = _fighter()

    def tokens(sphinx: Any) -> list[Token]:
        out = [_token(f"character:{fighter.sheet_id}", (0, 0))]
        if sphinx_square != "absent":
            out.append(_token(f"creature:{sphinx.subject_id}", sphinx_square))
        return out

    sphinx, spent = _sphinx(spent=0), _sphinx(spent=2)
    # Spent, it is silent wherever it stands.
    burst.fall([spent], fighter, tokens(spent))
    if outcome is None:
        burst.fall([sphinx], fighter, tokens(sphinx))
        return
    _held(lambda: burst.fall([sphinx], fighter, tokens(sphinx)), outcome, sphinx)


def _record(**kw: Any) -> Any:
    from afterworlds.models.rpg import ResolvedAdjudicationRecord

    base: dict[str, Any] = {
        "check_label": "r",
        "visibility": RollVisibility.SHOWN,
        "expression": "",
        "raw_rolls": (),
        "modifiers_json": "{}",
        "total": 0,
        "outcome": "undetermined",
        "sheet_effects": (),
        "source": "ai",
        "gm_cheating_at_roll": False,
    }
    return ResolvedAdjudicationRecord(**(base | kw))


def _edge(kind: str, subject: Any) -> Any:
    from afterworlds.models.rpg import SubjectRef, TurnEdge

    ref = SubjectRef(kind="creature", subject_id=subject.subject_id)
    return _record(turn_edge=TurnEdge(kind=kind, subject=ref))  # type: ignore[arg-type]


def test_a_falls_save_reads_the_sphinxs_reaction_from_the_turns_encounter() -> None:
    """The fall reads the encounter's coordination the Turn read: a Reaction
    spent there lets the save roll. Any record that could give it back first
    (the sphinx's own turn beginning, an encounter event), with the fall's
    order among them unrecorded, holds it again. Without an encounter
    document, no Reaction is spent. Unspent, it holds."""
    from afterworlds.models.rpg import EncounterEvent, SheetEffect

    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()

    def beside(holder: Any) -> list[Token]:  # 5 feet from the landed mover
        return [
            _token(f"character:{fighter.sheet_id}", (0, 0)),
            _token(f"creature:{holder.subject_id}", (1, 0)),
        ]

    tokens = beside(sphinx)
    roster = _roster(fighter, sphinx, dragon, begun=fighter)
    spent = _spent_reaction(roster, sphinx)
    burst.fall([sphinx], fighter, tokens, spent)
    burst.fall([sphinx], fighter, tokens, spent, (_edge("begin", dragon),))

    def held(document: Any, *records: Any) -> None:
        _held(
            lambda: burst.fall([sphinx], fighter, tokens, document, records),
            RefusalKind.UNSUPPORTED_CAPABILITY,
            sphinx,
        )

    held(roster)  # unspent
    held(None)  # no encounter tracked: the Reaction is never read spent
    held(spent, _edge("begin", sphinx))  # its turn may begin before the fall
    held(spent, _record(encounter_event=EncounterEvent(kind="end")))
    # An untimed Stunned is settled: no turn edge of the Turn lapses it.
    stunned = _sphinx(spent=0, conditions=["stunned"])
    burst.fall([stunned], fighter, beside(stunned), roster)
    burst.fall([stunned], fighter, beside(stunned), roster, (_edge("end", dragon),))
    # A down sphinx a record of the Turn heals may wake before the fall.
    down = _sphinx(spent=0, down=True, treatment="character")
    # (Placed and able, either holds: the controls above are not off the map.)
    _held(
        lambda: burst.fall(
            [stunned], fighter, beside(stunned), None, (_edge("begin", stunned),)
        ),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        stunned,
    )
    burst.fall([down], fighter, beside(down), roster)
    healed = SheetEffect(
        target="hit_points",
        operation="delta",
        value_json="5",
        subject_kind="creature",
        subject_id=down.subject_id,
    )
    _held(
        lambda: burst.fall(
            [down], fighter, beside(down), roster, (_record(sheet_effects=(healed,)),)
        ),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        down,
    )


def test_the_services_fall_check_passes_the_encounter_through() -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    fighter, sphinx = _fighter(), _sphinx(spent=0)
    tokens = (
        _token(f"character:{fighter.sheet_id}", (0, 0)),
        _token(f"creature:{sphinx.subject_id}", (1, 0)),
    )
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        aura_loader=lambda _story: [],
        template_loader=lambda _s, _k: [sphinx],
    )
    roster = _roster(fighter, sphinx, begun=fighter)
    service.fall_auras(uuid4(), fighter, tokens, _spent_reaction(roster, sphinx), ())
    _held(
        lambda: service.fall_auras(uuid4(), fighter, tokens, roster, ()),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )


def test_a_resumed_sequence_past_the_check_reads_the_same_sphinx() -> None:
    """A delivery checkpoint applied the check: the resumed Turn reads the
    story's sphinx all the same, so its reads match the paused Turn's."""
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import _STORY_ID
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    fighter, sphinx = _fighter(), _sphinx(spent=0)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        coordination_loader=actor_turn(fighter),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, _keys: [sphinx],
    )
    turn = [_stating(CLIMB), _stating(CLIMB)]
    paused = service.prepare_turn(_STORY_ID, fighter, turn)
    resumed = service.prepare_turn(_STORY_ID, fighter, turn, delivered=2)
    assert resumed.reads() == paused.reads()
    assert f"creature:{sphinx.subject_id}" in resumed.reads()["subjects"]


# ---------------------------------------------------------------------------
# As production wires the pass (sequences on): the selected C27 binding types
# Burst, so a roll it can answer is decided after the die. The holds above
# remain the precise refusals where no decision can be asked (sequences off),
# the range is unstated, or the roll is one the engine cannot yet resolve.
# ---------------------------------------------------------------------------


def _choose(
    proposals: list[RollProposal],
    *named: Any,
    stored: tuple[Any, ...] = (),
    answers: tuple[str, ...] = (),
    document: Any = None,
) -> dict[str, Any]:
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    return _choosing(_fighter(), proposals, named, stored, document, list(answers))


@pytest.mark.parametrize("answer", ["take", "decline"])
def test_the_gamemaster_decides_a_stored_sphinxs_burst_after_the_check(
    answer: str,
) -> None:
    """A GameMaster-run sphinx (no summon) named in range of the climb: the
    die rolls, then the GameMaster alone is asked once; a take adds the bound
    +2 and records its source, a decline is recorded and adds nothing."""
    sphinx = _sphinx(spent=0)
    out = _choose([_stating(CLIMB, sphinx)], stored=(sphinx,), answers=(answer,))
    assert out["rolled"] and len(out["asked"]) == 1 and not out["unasked"]
    assert "chooser" not in out  # never paused for the Sojourner
    [question] = out["asked"]
    assert "Burst of Ingenuity" in question and str(sphinx.subject_id) in question
    reactions = [r for r in out["reactions"] if r]
    if answer == "take":
        [[taken]] = reactions
        assert (taken["added"], taken["chooser"], taken["source"]) == (
            2,
            "gamemaster",
            f"{SPHINX}/{burst.ENTRY}",
        )
    else:
        assert not reactions and any(out["decisions"])  # the decline is recorded


def test_the_sphinxs_own_save_is_decided_whatever_the_range() -> None:
    """Its own roll needs no range: stated empty, the GameMaster is asked."""
    sphinx, dragon = _sphinx(spent=0), _wyrmling()
    out = _choose(
        [_stating(_breath(dragon, sphinx))], dragon, sphinx, answers=("take",)
    )
    [[taken]] = [r for r in out["reactions"] if r]
    assert taken["holder"]["id"] == str(sphinx.subject_id) and taken["added"] == 2


def test_a_forced_save_by_one_roller_in_range_is_decided() -> None:
    sphinx, dragon, wolf = _sphinx(spent=0), _wyrmling(), _mob("animals.wolf", hp=40)
    out = _choose(
        [_stating(_breath(dragon, wolf), sphinx)],
        dragon,
        wolf,
        stored=(sphinx,),
        answers=("take",),
    )
    assert len(out["asked"]) == 1 and out["changed"]


def test_a_range_named_once_for_several_savers_is_refused_as_ambiguous() -> None:
    """``auras_in_range`` says the sphinx is within 30 feet of *a* saver, not
    which: two wolves in one breath, or the sphinx's own save beside a wolf,
    named in the one list are refused before any die, pointing to
    ``reaction_coverage``. A spent sphinx bears on nothing, so its naming
    is no question."""
    sphinx, dragon = _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    for proposal, named in (
        (_stating(_breath(dragon, *wolves), sphinx), wolves),
        (_stating(_breath(dragon, wolves[0], sphinx), sphinx), (wolves[0], sphinx)),
    ):
        refusal = _held(
            lambda p=proposal, n=named: _choose(  # type: ignore[misc]
                [p], dragon, *n, stored=(sphinx,)
            ),
            RefusalKind.INVALID_SELECTION,
            sphinx,
        )
        assert "reaction_coverage" in refusal.detail
    spent = _sphinx(spent=2)
    out = _choose(
        [_stating(_breath(dragon, *wolves), spent)], dragon, *wolves, stored=(spent,)
    )
    assert out["rolled"] and not out["asked"]


def _covering(
    proposal: RollProposal, *coverage: tuple[Any, tuple[Any, ...]]
) -> RollProposal:
    """*proposal* (a save effect) with ``reaction_coverage``: each holder
    with the rollers the GameMaster places within its range."""
    from afterworlds.models.rpg import ReactionCoverage
    from tests.pipeline.rpg.test_creature_attacks import _ref

    area = proposal.creature_save_effect
    assert area is not None
    stated = tuple(
        ReactionCoverage(holder=_ref(h), rollers=tuple(_ref(r) for r in rollers))
        for h, rollers in coverage
    )
    return proposal.model_copy(
        update={
            "creature_save_effect": area.model_copy(
                update={"reaction_coverage": stated}
            )
        }
    )


def _rollers_asked(out: dict[str, Any], *subjects: Any) -> list[int]:
    """Which of *subjects* each GameMaster question names, in order."""
    return [
        next(n for n, s in enumerate(subjects) if str(s.subject_id) in q)
        for q in out["asked"]
    ]


def _records(
    proposals: list[RollProposal],
    *named: Any,
    stored: tuple[Any, ...] = (),
    answers: tuple[str, ...] = (),
) -> list[Any]:
    """:func:`_choose`'s run (sequences on, each ``decide_reaction`` answered
    with the next of *answers*), returning the delivered records."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.turn import TurnCreature
    from tests.pipeline.rpg import test_shared_damage as shared
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_prose_holds import _low_dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    left = list(answers)

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "probe"}]},
            )
            return result.model_copy(update={"content_parts": [part]})

    sheet = _fighter()
    by_id = {str(s.subject_id): s for s in (sheet, *named, *stored)}
    proposals = shared._on_its_turn(sheet, proposals)  # noqa: SLF001
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(sheet),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, keys: [
            s
            for s in stored
            if isinstance(s, TurnCreature)
            and s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        _low_dice(),
        provider=_Deciding(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    assert not left, left  # every scripted answer was asked for
    return list(result.proposals)


def _saves(record: Any) -> dict[str, Any]:
    """The record's save result by target id."""
    import json

    return {
        t["subject"]["subject_id"]: t["save"]
        for t in json.loads(record.modifiers_json)["targets"]
    }


def test_two_savers_with_only_one_in_range_asks_for_that_one_alone() -> None:
    """Two wolves in one breath, the sphinx within 30 feet of the first
    only: after the dice the GameMaster is asked about the first wolf's save
    and never the second's. A take adds 2 to that save alone and spends one
    Reaction and one use; a decline changes nothing and spends nothing."""
    sphinx, dragon = _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    breath = _covering(_stating(_breath(dragon, *wolves)), (sphinx, wolves[:1]))
    out = _choose([breath], dragon, *wolves, stored=(sphinx,), answers=("take",))
    assert out["rolled"] and not out["unasked"]
    assert _rollers_asked(out, *wolves) == [0]
    [[taken]] = [r for r in out["reactions"] if r]
    [[decided]] = [d for d in out["decisions"] if d]
    assert taken["die"] == decided["die"] and decided["decision"] == "take"

    import json

    def run(answer: str) -> tuple[Any, dict[str, Any]]:
        [record] = [  # the breath's record, beside the turn's edges
            r
            for r in _records(
                [breath], dragon, *wolves, stored=(sphinx,), answers=(answer,)
            )
            if "targets" in json.loads(r.modifiers_json or "{}")
        ]
        return record, _saves(record)

    took, with_take = run("take")
    kept, as_rolled = run("decline")
    first, second = (str(w.subject_id) for w in wolves)
    # Low dice: the same faces both ways, so only the bonus differs.
    assert json.dumps(with_take[second]) == json.dumps(as_rolled[second])
    assert json.dumps(with_take[first]) != json.dumps(as_rolled[first])
    assert [str(r.subject_id) for r in took.reactions_taken] == [str(sphinx.subject_id)]

    # The use spent: the one effect on the sphinx (the breath damages wolves).
    def on_sphinx(record: Any) -> list[Any]:
        return [e for e in record.sheet_effects if e.subject_id == sphinx.subject_id]

    assert len(on_sphinx(took)) == 1, took.sheet_effects
    assert not kept.reactions_taken and not on_sphinx(kept)
    # Out of range of the first: asked about the second alone.
    other = _covering(_stating(_breath(dragon, *wolves)), (sphinx, wolves[1:]))
    out = _choose([other], dragon, *wolves, stored=(sphinx,), answers=("decline",))
    assert _rollers_asked(out, *wolves) == [1] and not out["changed"]


@pytest.mark.parametrize(
    ("shape", "answers", "asked", "taken"),
    [
        ("both_in_range", ("decline", "take"), [0, 1], 1),
        ("both_in_range", ("take",), [0], 0),  # its Reaction is spent
        ("both_in_range", ("decline", "decline"), [0, 1], None),
        ("self_plus_one", ("decline", "take"), [0, 2], 2),
        ("self_plus_one", ("take",), [0], 0),
    ],
)
def test_a_holder_answers_each_roller_it_covers_until_it_takes(
    shape: str, answers: tuple[str, ...], asked: list[int], taken: int | None
) -> None:
    """Stated per roller, one holder answers each save it covers (two wolves,
    or its own save beside the one wolf in range), in order: a decline asks
    the next, a take spends its one Reaction and one use and asks nothing
    more. The take adds 2 to that save alone; every other save matches the
    all-decline run; a wolf out of range is never asked."""
    import json

    sphinx, dragon = _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    if shape == "self_plus_one":
        breath = _covering(
            _stating(_breath(dragon, *wolves, sphinx)), (sphinx, wolves[:1])
        )
        named: tuple[Any, ...] = (*wolves, sphinx)
    else:
        breath = _covering(_stating(_breath(dragon, *wolves)), (sphinx, wolves))
        named = wolves
    subjects = (*wolves, sphinx)
    out = _choose([breath], dragon, *named, stored=(sphinx,), answers=answers)
    assert out["rolled"] and not out["unasked"]
    assert _rollers_asked(out, *subjects) == asked
    [decided] = [d for d in out["decisions"] if d]
    assert [d["decision"] for d in decided] == list(answers)
    assert len({d["die"] for d in decided}) == len(decided)  # one per die
    reactions = [r for r in out["reactions"] if r]
    if taken is None:
        assert not reactions
    else:
        [[take]] = reactions
        assert take["die"] == decided[-1]["die"] and take["added"] == 2

    def run(script: tuple[str, ...]) -> tuple[Any, dict[str, Any]]:
        [record] = [
            r
            for r in _records(
                [breath], dragon, *named, stored=(sphinx,), answers=script
            )
            if "targets" in json.loads(r.modifiers_json or "{}")
        ]
        return record, _saves(record)

    record, saves = run(answers)
    _, as_rolled = run(("decline", "decline"))  # each covered save declined
    ids = [str(s.subject_id) for s in subjects]
    for n, subject in enumerate(ids):
        if subject not in saves:
            continue  # the sphinx is no target of the two-wolf breath
        same = json.dumps(saves[subject]) == json.dumps(as_rolled[subject])
        assert same is (n != taken), (n, saves[subject])
    on_sphinx = [e for e in record.sheet_effects if e.subject_id == sphinx.subject_id]
    if taken is None:
        assert not record.reactions_taken and not on_sphinx
    else:
        assert [str(r.subject_id) for r in record.reactions_taken] == [ids[2]]
        assert len(on_sphinx) == 1, record.sheet_effects  # one use, once


def test_a_second_holder_with_its_range_unstated_is_asked_before_any_die() -> None:
    """Sibling of the per-roller range: beside a sphinx that bears (stated
    per roller, or caught in the breath itself), a second able sphinx whose
    range ``auras_in_range`` leaves unstated is asked before any die, never
    left out; and a sphinx caught beside a wolf with no range stated is
    asked, never widened to the wolf's save. Stated empty, the range is
    known: the covering sphinx alone is asked, and the caught sphinx its own
    save alone."""
    dragon = _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    first, second = _sphinx(spent=0), _sphinx(spent=0)
    covered = _covering(_breath(dragon, *wolves), (first, wolves[:1]))
    caught = _breath(dragon, wolves[0], first)
    for proposal, named, stored in (
        (covered, wolves, (first, second)),
        (caught, (wolves[0], first), (first, second)),
        (caught, (wolves[0], first), (first,)),
    ):
        asked = _held(
            lambda p=proposal, n=named, s=stored: _choose(  # type: ignore[misc]
                [p], dragon, *n, stored=s
            ),
            RefusalKind.MISSING_STATE,
            first,
            second,
        )
        assert asked.detail == burst._ASKED  # noqa: SLF001
    out = _choose(
        [_covering(_stating(_breath(dragon, *wolves)), (first, wolves[:1]))],
        dragon,
        *wolves,
        stored=(first, second),
        answers=("decline",),
    )
    assert _rollers_asked(out, *wolves) == [0]
    out = _choose(
        [_stating(caught)], dragon, wolves[0], first, stored=(first,), answers=("take",)
    )
    assert _rollers_asked(out, wolves[0], first) == [1]


def test_the_sojourners_familiar_is_asked_with_no_hidden_number() -> None:
    """A familiar sphinx within 30 feet of one wolf of two, or of both: the
    Sojourner is asked (the pause is theirs) with the die and the bonus only,
    never the save's DC, total or the other wolf."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    fighter, dragon = _fighter(), _wyrmling()
    familiar = _familiar(fighter, CreaturePresence.PRESENT)
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    for near in (wolves[:1], wolves):
        breath = _covering(_stating(_breath(dragon, *wolves)), (familiar, near))
        out = _choosing(fighter, [breath], (dragon, *wolves), (familiar,), None, [])
        assert out["chooser"] == "sojourner" and not out["asked"]
        prompt = out["paused"]
        assert "Burst of Ingenuity" in prompt and "add 2" in prompt
        for hidden in ("DC", "total", str(wolves[1].subject_id)):
            assert hidden not in prompt, prompt


def _by_id(*holders: Any) -> list[Any]:
    """*holders* in the engine's asking order (the GameMaster's, by id)."""
    return sorted(holders, key=lambda h: str(h.subject_id))


def _spends(record: Any, holder: Any) -> int:
    return sum(e.subject_id == holder.subject_id for e in record.sheet_effects)


@pytest.mark.parametrize(
    "script", [("take", "take"), ("take", "decline"), ("decline", "take")]
)
def test_two_sphinxes_answer_one_check_in_turn_and_their_bonuses_add(
    script: tuple[str, str],
) -> None:
    """Two GameMaster sphinxes in range of one climb: each is asked on its
    own, once, by id; each take adds its own +2 (SRD 5.2.1 has no same-name
    rule for creature traits) and spends that holder's use and Reaction
    alone. The total is the die plus the climb's modifiers plus every take."""
    first, second = _by_id(_sphinx(spent=0), _sphinx(spent=0))
    climb = _stating(CLIMB, first, second)
    out = _choose([climb], stored=(first, second), answers=script)
    assert len(out["asked"]) == 2 and not out["unasked"]
    assert _rollers_asked_holders(out, first, second) == [0, 1]

    def climbed(answers: tuple[str, ...]) -> Any:
        [found] = [
            r
            for r in _records([climb], stored=(first, second), answers=answers)
            if r.check_label == CLIMB.check_label
        ]
        return found

    record, base = climbed(script), climbed(("decline",) * 2)
    takes = script.count("take")
    assert record.total == base.total + 2 * takes
    reactions = json.loads(record.modifiers_json).get("reactions") or []
    holders = [first, second]
    assert [r["holder"]["id"] for r in reactions] == [
        str(h.subject_id) for h, a in zip(holders, script, strict=True) if a == "take"
    ]
    assert all(r["added"] == 2 and r["die"] == reactions[0]["die"] for r in reactions)
    for holder, answer in zip(holders, script, strict=True):
        assert _spends(record, holder) == (answer == "take")
    assert [str(r.subject_id) for r in record.reactions_taken] == [
        r["holder"]["id"] for r in reactions
    ]
    decided = json.loads(record.modifiers_json)["reaction_decisions"]
    assert [d["decision"] for d in decided] == list(script)


@pytest.mark.parametrize("first", ["take", "decline"])
def test_a_holders_own_later_turn_renews_its_reaction_within_the_turn(
    first: str,
) -> None:
    """A climb, the Fighter's turn ends, the sphinx's own turn begins, a
    second climb. SRD 5.2.1: a Reaction taken returns at the start of the
    taker's next turn. So a take on the first climb leaves it asked again on
    the second; a decline leaves it unspent and asked again too. Never held
    (the lifted over-hold), and its 2/Day uses are spent once per take."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    roster = _roster(fighter, sphinx, begun=fighter)
    turn = [
        _stating(CLIMB, sphinx),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", sphinx),
        _stating(CLIMB, sphinx),
    ]
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    out = _choosing(fighter, turn, (), (sphinx,), roster, [first, "take"])
    assert out["rolled"] and not out["unasked"]
    assert len(out["asked"]) == 2, out["asked"]
    taken = [r for r in out["reactions"] if r]
    assert len(taken) == (2 if first == "take" else 1), taken


def test_a_renewed_holder_with_no_use_left_is_not_asked_again() -> None:
    """Its last daily use taken on the first climb: its own turn start
    renews the Reaction, but no use is left, so the second climb rolls
    unasked rather than refusing after a die."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    fighter, sphinx = _fighter(), _sphinx(spent=1)
    roster = _roster(fighter, sphinx, begun=fighter)
    turn = [
        _stating(CLIMB, sphinx),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", sphinx),
        _stating(CLIMB, sphinx),
    ]
    out = _choosing(fighter, turn, (), (sphinx,), roster, ["take"])
    assert out["rolled"] and len(out["asked"]) == 1, out["asked"]
    assert len([r for r in out["reactions"] if r]) == 1


def test_without_its_own_turn_start_a_spent_holder_is_not_asked_again() -> None:
    """Control: another creature's turn begins instead, so the sphinx's take
    on the first climb still spends its Reaction and the second climb is not
    asked (it rolls as made)."""
    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    roster = _roster(fighter, dragon, sphinx, begun=fighter)
    turn = [
        _stating(CLIMB, sphinx),
        _turn_edge("end_turn", fighter),
        _turn_edge("begin_turn", dragon),
        _stating(CLIMB, sphinx),
    ]
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    out = _choosing(fighter, turn, (dragon,), (sphinx,), roster, ["take"])
    assert out["rolled"] and len(out["asked"]) == 1, out["asked"]


def _rollers_asked_holders(out: dict[str, Any], *holders: Any) -> list[int]:
    """Which of *holders* each GameMaster question asks about, in order."""
    return [
        next(n for n, h in enumerate(holders) if str(h.subject_id) in q)
        for q in out["asked"]
    ]


def test_two_holders_per_roller_each_answer_their_own_rollers() -> None:
    """Stated per roller: one sphinx near each wolf of a breath, then both
    near the same wolf. Each holder is asked only on the saves it covers, and
    two takes on one wolf's save add 4; the other wolf's save is as rolled."""
    dragon = _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    first, second = _by_id(_sphinx(spent=0), _sphinx(spent=0))
    apart = _covering(
        _stating(_breath(dragon, *wolves)), (first, wolves[:1]), (second, wolves[1:])
    )
    together = _covering(
        _stating(_breath(dragon, *wolves)), (first, wolves[:1]), (second, wolves[:1])
    )

    def saves(proposal: RollProposal, script: tuple[str, ...]) -> dict[str, Any]:
        [record] = [
            r
            for r in _records(
                [proposal], dragon, *wolves, stored=(first, second), answers=script
            )
            if "targets" in json.loads(r.modifiers_json or "{}")
        ]
        return _saves(record)

    out = _choose(
        [apart], dragon, *wolves, stored=(first, second), answers=("take",) * 2
    )
    assert _rollers_asked(out, *wolves) == [0, 1]
    assert _rollers_asked_holders(out, first, second) == [0, 1]
    out = _choose(
        [together], dragon, *wolves, stored=(first, second), answers=("take",) * 2
    )
    assert _rollers_asked(out, *wolves) == [0, 0]
    assert _rollers_asked_holders(out, first, second) == [0, 1]
    w0, w1 = (str(w.subject_id) for w in wolves)
    rolled = saves(together, ("decline",) * 2)
    both = saves(together, ("take", "take"))
    assert both[w0]["total"] == rolled[w0]["total"] + 4
    assert json.dumps(both[w1]) == json.dumps(rolled[w1])


def test_one_holder_that_cannot_execute_keeps_the_hold_for_all() -> None:
    """Beside an able sphinx, a second whose uses are unrecorded (whether one
    is left is unknown) holds the whole roll before any die: no holder is
    silently left out, and neither is asked."""
    dragon = _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    able, unrecorded = _sphinx(spent=0), _sphinx()
    breath = _covering(
        _stating(_breath(dragon, *wolves)), (able, wolves[:1]), (unrecorded, wolves)
    )
    _held(
        lambda: _choose([breath], dragon, *wolves, stored=(able, unrecorded)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        able,
        unrecorded,
    )
    _held(
        lambda: _choose([_stating(CLIMB, able, unrecorded)], stored=(able, unrecorded)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        able,
        unrecorded,
    )


@pytest.mark.parametrize(
    "claim",
    ["non_target", "own_save", "repeated_roller", "twice", "both_lists", "no_holder"],
)
def test_reaction_coverage_claims_are_checked_before_any_die(claim: str) -> None:
    """Each claim the contract forbids is refused before any die, naming no
    holder: a roller that is not a target, the holder's own save, a roller
    repeated, a holder named twice or also in ``auras_in_range``, and a
    creature holding no such Reaction (a wolf, or a sphinx the story lacks)."""
    sphinx, dragon = _sphinx(spent=0), _wyrmling()
    wolves = (_mob("animals.wolf", hp=40), _mob("animals.wolf", hp=40))
    stranger = _mob("animals.wolf", hp=40)
    breath = _stating(_breath(dragon, *wolves))
    stored: tuple[Any, ...] = (sphinx,)
    if claim == "non_target":
        breath = _covering(breath, (sphinx, (stranger,)))
    elif claim == "own_save":
        breath = _covering(
            _stating(_breath(dragon, wolves[0], sphinx)), (sphinx, (sphinx,))
        )
    elif claim == "repeated_roller":
        breath = _covering(breath, (sphinx, (wolves[0], wolves[0])))
    elif claim == "twice":
        breath = _covering(breath, (sphinx, wolves[:1]), (sphinx, wolves[1:]))
    elif claim == "both_lists":
        breath = _covering(_stating(_breath(dragon, *wolves), sphinx), (sphinx, wolves))
    else:
        breath, stored = _covering(breath, (wolves[1], wolves[:1])), ()
    for run in (
        lambda: _choose([breath], dragon, *wolves, sphinx, stored=stored),
        lambda: _play(_fighter(), [breath], dragon, *wolves, sphinx, stored=stored),
    ):
        refusal = _held(run, RefusalKind.INVALID_SELECTION, sphinx)
        assert refusal.detail.startswith("reaction_coverage "), refusal.detail


def test_a_historic_save_effect_dump_reads_with_no_coverage() -> None:
    """The field is optional: a dump from before it reads as unstated, and a
    selection without it dumps as before (``exclude_none``)."""
    from afterworlds.models.rpg import CreatureSaveEffectSelection

    area = _breath(_wyrmling(), _mob("animals.wolf")).creature_save_effect
    assert area is not None
    dumped = area.model_dump(mode="json", exclude_none=True)
    assert "reaction_coverage" not in dumped
    assert CreatureSaveEffectSelection.model_validate(dumped).reaction_coverage is None


def test_a_spent_or_out_of_range_sphinx_is_never_asked() -> None:
    spent = _sphinx(spent=2)
    out = _choose([_stating(CLIMB, spent)], stored=(spent,))
    assert out["rolled"] and not out["asked"] and not out["changed"]
    able = _sphinx(spent=0)
    out = _choose([_stating(CLIMB)], stored=(able,))  # stated empty
    assert out["rolled"] and not out["asked"] and not out["changed"]


def test_unrecorded_uses_keep_the_hold_with_sequences() -> None:
    """No usage counters recorded: whether a use is left is unknown, so the
    named sphinx is not asked and the check is refused before any die."""
    sphinx = _sphinx()
    _held(
        lambda: _choose([_stating(CLIMB, sphinx)], stored=(sphinx,)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )


def test_initiative_range_is_stated_per_roller_before_any_die() -> None:
    """Initiative now reads the bonus (positives:
    ``test_initiative_burst.py``). Its range is per roller, as a save
    effect's: unstated beside another roller it is asked, and one
    ``auras_in_range`` naming for the sphinx's own roll and the Fighter's is
    ambiguous, pointing to ``reaction_coverage``. Neither names the sphinx."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    def run(proposal: RollProposal) -> Any:
        return _choosing(fighter, [proposal], (sphinx,), (), TurnCoordination(), [])

    start = _start([fighter, sphinx])
    asked = _held(lambda: run(start), RefusalKind.MISSING_STATE, sphinx)
    assert asked.detail == burst._ASKED  # noqa: SLF001
    named = _held(
        lambda: run(_stating(start, sphinx)), RefusalKind.INVALID_SELECTION, sphinx
    )
    assert "reaction_coverage" in named.detail
