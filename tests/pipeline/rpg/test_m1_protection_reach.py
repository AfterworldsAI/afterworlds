"""CRD Issue 15d (#231 M1): Protection, Protective Magic and the map
against stated ranges (:mod:`afterworlds.pipeline.rpg.aura_reach`).

* **Protective Magic** (the Lich, Mage and Archmage) is ruled out only by a
  condition the holder actually has. One the preflight only projects (an
  earlier operation of the Turn might apply it) no longer silences it.
* **Protection** (the Shield Guardian, ``monsters-A-Z.md``:15147) stays held
  wherever the map places a named guardian: no typed reach exists, so the
  map never lifts it. It is discovered story-wide whatever Bound's table
  holds. A map placing a named guardian beyond Bound's 60 feet of every
  damaged creature contradicts the naming and is refused.
* **Roster auras and Burst of Ingenuity.** A stated ``auras_in_range`` (and
  Burst's ``reaction_coverage``) the map contradicts is refused before any
  die: a named holder beyond reach; an omitted distance-only holder, an
  omitted Emanation along an open line, or an omitted sphinx within 30 feet.
  A stale, coarse or hidden placement never authorizes anything.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.mapper.models import Snapshot, Token, blank_snapshot
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import aura_reach, burst, hit_reactions, prose_holds
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_prose_holds import (
    _ENDS_AT_ITS_TURN,
    _caught,
    _dead,
    _edge,
    _low_dice,
    _mob,
    _roster,
    _stating,
)
from tests.pipeline.rpg.test_prose_holds import _fighter as _veteran
from tests.pipeline.rpg.test_shared_damage import _fighter, _play, _swing
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _proposal
from tests.rpg_characters import item

CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
GUARDIAN = "monsters.shield_guardian.shield_guardian"
MAGE = "monsters.mages.mage"
HEZROU = "monsters.hezrou.hezrou"
MOUTHER = "monsters.gibbering_mouther.gibbering_mouther"
PIT_FIEND = "monsters.pit_fiend.pit_fiend"
CAPTAIN = "monsters.hobgoblins.hobgoblin_captain"
WOLF = "animals.wolf"
_MONSTERS = (
    Path(__file__).resolve().parents[3]
    / "docs/sources/community/dnd-5e-srd-markdown/monsters-A-Z.md"
).read_text(encoding="utf-8")
_PRECISE = "auras_in_range does not match"


def _entry(name: str, after: str) -> str:
    """The text of *name*'s entry in the stat block headed *after*."""
    block = _MONSTERS[_MONSTERS.index(f"### {after}") :]
    found = re.search(rf"\*\*_{re.escape(name)}\._\*\*(.*)", block)
    assert found is not None, name
    return found.group(1)


def _token(
    subject: TurnSubject, square: tuple[int, int] | None, *, hidden: bool = False
) -> Token:
    return Token(
        token_id=f"t-{subject.subject_id}",
        glyph="x",
        ref=aura_reach.token_ref(subject),
        side="hostile" if hidden else "neutral",
        square=square,
        hidden=hidden,
    )


def _snap(*tokens: Token, wall: int | None = None) -> Snapshot:
    """A 20 by 3 floor; *wall*: a wall along the west edge of that column."""
    blank = blank_snapshot(20, 3)
    row = " " * 21 if wall is None else " " * wall + "|" + " " * (20 - wall)
    return blank.model_copy(
        update={
            "terrain": tuple("." * 20 for _ in range(3)),
            "vwalls": tuple(row for _ in range(3)),
            "tokens": tokens,
        }
    )


def _placement(
    truth: Snapshot, unseen: frozenset[str] = frozenset()
) -> aura_reach.Placement:
    """*truth* with the party's projection stated outright: shown every
    token but the flagged-hidden ones and those of *unseen* refs."""
    shown = tuple(t for t in truth.tokens if not t.hidden and t.ref not in unseen)
    return aura_reach.Placement(truth, truth.model_copy(update={"tokens": shown}))


def _placed(
    *placed: tuple[TurnSubject, tuple[int, int] | None], wall: int | None = None
) -> aura_reach.Placement:
    return _placement(_snap(*(_token(s, q) for s, q in placed), wall=wall))


def _ref(subject: TurnSubject) -> SubjectRef:
    if isinstance(subject, TurnCreature):
        return SubjectRef(kind="creature", subject_id=subject.subject_id)
    return SubjectRef(kind="character", subject_id=subject.subject_id)


def _key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def _condition(
    subject: TurnCreature, kind: ConditionKind, *, timed: bool = False
) -> TurnCreature:
    instance = ConditionInstance(
        instance_id=f"m1-pr-{kind.value}",
        condition=kind,
        visibility="visible",  # type: ignore[arg-type]
        ends=_ENDS_AT_ITS_TURN if timed else None,
    )
    state = subject.stored.state.model_copy(update={"conditions": (instance,)})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _with(subject: TurnCreature, *, projected: bool) -> TurnCreature:
    """*subject* Incapacitated: recorded, or only projected by the preflight."""
    out = _condition(subject, ConditionKind.INCAPACITATED)
    if projected:
        [instance] = out.stored.state.conditions or ()
        out = dataclasses.replace(out, speculative=frozenset({instance.instance_id}))
    return out


def _contradicted(call: Any, *, hidden: bool = False) -> AdjudicationRefusal:
    refusal = _caught(call)
    assert refusal.kind is RefusalKind.INVALID_SELECTION, refusal
    lowered = refusal.detail.lower()
    for word in ("hezrou", "stench", "mouther", "authority", "hobgoblin", "sphinx"):
        assert word not in lowered
    if hidden:
        assert refusal.detail == "this action can't be resolved here yet", refusal
        assert isinstance(refusal.__cause__, AdjudicationRefusal)
        assert _PRECISE in refusal.__cause__.detail
    else:
        assert _PRECISE in refusal.detail, refusal
    return refusal


# ---------------------------------------------------------------------------
# Source pins
# ---------------------------------------------------------------------------

_BLOCKS = {
    "monsters.ghast.ghast": "Ghast",
    MOUTHER: "Gibbering Mouther",
    HEZROU: "Hezrou",
    PIT_FIEND: "Pit Fiend",
    "monsters.sea_hag.sea_hag": "Sea Hag",
    CAPTAIN: "Hobgoblin Captain",
}


def test_every_roster_aura_has_its_printed_reach() -> None:
    """Each roster holder's reach is the number its own line prints. A new
    roster holder without a reach fails here: the omission is visible."""
    assert set(aura_reach.REACH) == set(prose_holds.START_TURN_AURAS) | set(
        prose_holds.AURA_OF_AUTHORITY
    )
    for template, (entry, feet) in aura_reach.REACH.items():
        text = _entry(entry, _BLOCKS[template])
        assert re.search(rf"\b{feet}(-foot| feet)\b", text), (template, text)


def test_only_unqualified_traits_judge_an_omission() -> None:
    """``[]`` within reach is a contradiction only where the printed target
    is any creature, with no ally, enemy, sight, kind or immunity test. Of
    those, an Emanation (an area, whose lines Total Cover can block,
    ``rules-glossary.md``:221) needs an open line; the rest distance only."""
    words = ("enemy", "allies", "can see", "immune", "beast")
    for template, (entry, _) in aura_reach.REACH.items():
        text = _entry(entry, _BLOCKS[template]).lower()
        unqualified = not any(w in text for w in words)
        judged = template in aura_reach.DISTANCE_ONLY | aura_reach.EMANATIONS
        assert judged == unqualified, template
        if judged:
            assert (template in aura_reach.EMANATIONS) == ("emanation" in text)


def test_the_printed_reaches_of_the_guardian_and_the_sphinx() -> None:
    assert "within 5 feet of the guardian" in _entry("Protection", "Shield Guardian")
    assert aura_reach.PROTECTION_FT == 5
    bound = _entry("Bound", "Shield Guardian")
    assert "within 60 feet of the amulet's wearer" in bound
    assert aura_reach.BOUND_FT == 60
    sphinx = _entry(f"{burst.ENTRY} (2/Day)", "Sphinx of Wonder")
    assert "another creature within 30 feet" in sphinx
    assert burst.RANGE_FT == 30


# ---------------------------------------------------------------------------
# The placement
# ---------------------------------------------------------------------------


def test_feet_between_reads_nearest_squares_and_refuses_to_guess() -> None:
    a, b = _mob(HEZROU), _mob(WOLF)
    assert aura_reach.feet_between(a, b, [_token(a, (0, 0)), _token(b, (2, 1))]) == 10
    assert aura_reach.feet_between(a, b, [_token(a, (0, 0)), _token(b, None)]) is None
    assert aura_reach.feet_between(a, b, [_token(a, (0, 0))]) is None
    placed = _placed((a, (0, 0)), (b, (2, 1)))
    assert placed.feet(a, b) == 10
    # A token an earlier operation can move is not read.
    assert placed.without([_key(b)]).feet(a, b) is None


def test_an_open_line_needs_no_wall_and_reach() -> None:
    a, b = _mob(HEZROU), _mob(WOLF)
    assert _placed((a, (0, 0)), (b, (2, 0))).open_within(a, b, 10)
    assert not _placed((a, (0, 0)), (b, (2, 0)), wall=1).open_within(a, b, 10)
    assert not _placed((a, (0, 0)), (b, (3, 0))).open_within(a, b, 10)
    # Unspecified terrain is solid: no line is confirmed through it.
    unmapped = _snap(_token(a, (0, 0)), _token(b, (2, 0))).model_copy(
        update={"terrain": tuple(" " * 20 for _ in range(3))}
    )
    assert not _placement(unmapped).open_within(a, b, 10)


# ---------------------------------------------------------------------------
# Roster auras: auras_in_range against the map
# ---------------------------------------------------------------------------


def _check(
    holder: TurnSubject,
    other: TurnSubject,
    feet: int | None,
    named: bool,
    *,
    start: bool = True,
    wall: int | None = None,
    settled: bool = True,
    hidden: bool = False,
    unseen: frozenset[str] = frozenset(),
) -> None:
    square = None if feet is None else (feet // 5, 0)
    tokens = (_token(holder, (0, 0), hidden=hidden), _token(other, square))
    aura_reach.check_map(
        [holder],
        [holder, other],
        str(other.subject_id) if start else None,
        set() if start else {str(other.subject_id)},
        (_ref(holder),) if named else (),
        _placement(_snap(*tokens, wall=wall), unseen),
        settled=frozenset({str(holder.subject_id)} if settled else ()),
    )


def test_an_empty_list_beside_a_distance_only_aura_in_reach_is_refused() -> None:
    """Gibbering: "any creature that starts its turn within 20 feet"."""
    holder, wolf = _mob(MOUTHER, hp=100), _mob(WOLF)
    _contradicted(lambda: _check(holder, wolf, 20, named=False))
    _check(holder, wolf, 25, named=False)  # out of reach: [] is right
    _check(holder, wolf, None, named=False)  # coarse: the GameMaster stands
    # Distance only: a wall does not stop it.
    _contradicted(lambda: _check(holder, wolf, 20, named=False, wall=1))


def test_an_emanations_empty_list_is_refused_only_along_an_open_line() -> None:
    """The Hezrou's Stench, a 10-foot Emanation (``rules-glossary.md``:221,
    :758): a creature 10 feet away is in it unless Total Cover blocks every
    line. With a confirmed open line, ``[]`` is refused; behind a wall, or
    on unmapped ground, the GameMaster's ``[]`` stands."""
    holder, wolf = _mob(HEZROU, hp=100), _mob(WOLF)
    _contradicted(lambda: _check(holder, wolf, 10, named=False))
    _check(holder, wolf, 10, named=False, wall=1)
    _check(holder, wolf, 15, named=False)


def test_a_named_holder_beyond_its_reach_is_refused() -> None:
    holder, wolf = _mob(HEZROU, hp=100), _mob(WOLF)
    _contradicted(lambda: _check(holder, wolf, 15, named=True))
    _check(holder, wolf, 10, named=True)  # in reach: check_covering holds it
    # Behind a wall, a named Emanation in reach is no contradiction either.
    _check(holder, wolf, 10, named=True, wall=1)


def test_a_qualified_auras_empty_list_stands_in_reach() -> None:
    """The Pit Fiend's "any enemy" and Aura of Authority's allies: ``[]``
    in reach can be right (an ally of the fiend, not the captain's ally)."""
    fiend, captain, wolf = _mob(PIT_FIEND, hp=300), _mob(CAPTAIN), _mob(WOLF)
    _check(fiend, wolf, 5, named=False)
    _check(captain, wolf, 5, named=False, start=False)
    # Named, yet beyond its 10 feet of the roller: contradicted.
    _contradicted(lambda: _check(captain, wolf, 15, named=True, start=False))
    _check(captain, wolf, 10, named=True, start=False)


def test_aura_of_authoritys_own_roll_needs_no_range() -> None:
    """ "The hobgoblin and its allies": the captain's own roll is
    :func:`.prose_holds.refuse_authority`'s; the map judges no range for it,
    named or not, wherever the list is."""
    captain = _mob(CAPTAIN)
    tokens = (_token(captain, (0, 0)),)
    for named in ((), (_ref(captain),)):
        aura_reach.check_map(
            [captain],
            [captain],
            None,
            {str(captain.subject_id)},
            named,
            _placement(_snap(*tokens)),
            settled=frozenset({str(captain.subject_id)}),
        )


def test_gibbering_off_while_incapacitated_is_no_omission() -> None:
    """Gibbering works "while it doesn't have the Incapacitated condition".
    Unconscious (Incapacitated) or dead, its ``[]`` stands; a timed
    Incapacitated that may lapse this Turn leaves the omission unjudged
    too (the trait may or may not work), while naming it still holds."""
    wolf = _mob(WOLF)
    mouther = _mob(MOUTHER, hp=100)
    asleep = _condition(mouther, ConditionKind.UNCONSCIOUS)
    stunned = _condition(mouther, ConditionKind.STUNNED, timed=True)
    for off in (asleep, stunned, _dead(_mob(MOUTHER, hp=100))):
        _check(off, wolf, 5, named=False)
    # Named beyond reach: the timed one may babble, so the naming is judged.
    _contradicted(lambda: _check(stunned, wolf, 25, named=True))
    _check(asleep, wolf, 25, named=True)  # its naming bears on nothing


def test_an_omission_is_judged_only_for_a_settled_holder() -> None:
    """An earlier operation of the Turn might change the holder (its
    conditions, its life): its ``[]`` is not judged."""
    holder, wolf = _mob(MOUTHER, hp=100), _mob(WOLF)
    _check(holder, wolf, 20, named=False, settled=False)
    _contradicted(lambda: _check(holder, wolf, 25, named=True, settled=False))


def test_unstated_is_check_coverings_question() -> None:
    holder, wolf = _mob(HEZROU, hp=100), _mob(WOLF)
    aura_reach.check_map(
        [holder],
        [holder, wolf],
        str(wolf.subject_id),
        set(),
        None,
        _placed((holder, (0, 0)), (wolf, (1, 0))),
    )


def test_a_hidden_holder_refuses_without_disclosing_its_place() -> None:
    holder, wolf = _mob(MOUTHER, hp=100), _mob(WOLF)
    _contradicted(
        lambda: _check(holder, wolf, 20, named=False, hidden=True), hidden=True
    )


def test_an_unflagged_combatant_the_party_cannot_see_is_not_disclosed() -> None:
    """Out of the party's projection (behind a wall, say) with no hidden
    flag: the projection, not the flag, keeps the place undisclosed."""
    holder, wolf = _mob(MOUTHER, hp=100), _mob(WOLF)
    for subject in (holder, wolf):
        unseen = frozenset({aura_reach.token_ref(subject)})
        _contradicted(
            lambda unseen=unseen: _check(holder, wolf, 20, named=False, unseen=unseen),
            hidden=True,
        )


def test_the_tables_are_what_catch_the_omission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without them, ``[]`` beside a mouther or an
    open-line hezrou in reach passes silently, the wrong answer stopped."""
    mouther, hezrou, wolf = _mob(MOUTHER, hp=100), _mob(HEZROU, hp=100), _mob(WOLF)
    monkeypatch.setattr(aura_reach, "DISTANCE_ONLY", frozenset())
    monkeypatch.setattr(aura_reach, "EMANATIONS", frozenset())
    _check(mouther, wolf, 5, named=False)
    _check(hezrou, wolf, 5, named=False)


# -- the roster's turn start through the pass ---------------------------------


@pytest.fixture()
def mapped(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Pass *placement* to every adjudication, as the orchestrator does."""

    current: list[aura_reach.Placement | None] = [None]
    real = RpgAdjudicationPassService.adjudicate

    def adjudicate(self: Any, *args: Any, **kw: Any) -> Any:
        kw["placement"] = current[0]
        return real(self, *args, **kw)

    monkeypatch.setattr(RpgAdjudicationPassService, "adjudicate", adjudicate)

    def use(placement: aura_reach.Placement | None) -> None:
        current[0] = placement

    return use


def _turn_start(sheet: Any, holder: Any, *named: Any) -> Any:
    """The sheet's turn start, the roster holding *holder*; the list states
    *named*. Returns the dice, so a die drawn shows."""
    by_id = {str(s.subject_id): s for s in (sheet, holder)}
    dice = _low_dice()
    document = _roster(sheet, holder)
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_FakeProvider(
            [_stating(_edge(sheet), *named).model_dump(mode="json", exclude_none=True)]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def test_a_turn_start_beside_a_mouther_reads_the_map(mapped: Any) -> None:
    """The pass: ``[]`` with the roster's mouther 20 feet away is refused
    before any die; 25 feet away the turn starts; no map, as before."""
    sheet, mouther = _veteran(), _mob(MOUTHER, hp=100)
    mapped(_placed((sheet, (0, 0)), (mouther, (4, 0))))
    _contradicted(lambda: _turn_start(sheet, mouther))
    mapped(_placed((sheet, (0, 0)), (mouther, (5, 0))))
    _turn_start(sheet, mouther)
    mapped(None)
    _turn_start(sheet, mouther)


def test_a_turn_start_beside_a_hezrou_reads_walls(mapped: Any) -> None:
    """The pass, the Hezrou's 10-foot Emanation: ``[]`` with an open line is
    refused; the same 10 feet behind a wall, the turn starts."""
    sheet, hezrou = _veteran(), _mob(HEZROU, hp=136)
    mapped(_placed((sheet, (0, 0)), (hezrou, (2, 0))))
    _contradicted(lambda: _turn_start(sheet, hezrou))
    mapped(_placed((sheet, (0, 0)), (hezrou, (2, 0)), wall=1))
    _turn_start(sheet, hezrou)


def test_an_unread_creature_never_counts_as_beyond_reach() -> None:
    """A named holder whose bearing creature the Turn could not read (no
    subject to measure) is not contradicted, whatever the map shows."""
    holder, wolf = _mob(HEZROU, hp=100), _mob(WOLF)
    aura_reach.check_map(
        [holder],
        [holder],  # the wolf unread
        str(wolf.subject_id),
        set(),
        (_ref(holder),),
        _placed((holder, (0, 0)), (wolf, (10, 0))),
        settled=frozenset({str(holder.subject_id)}),
    )


def test_an_overridden_holder_refuses_as_it_does_without_a_map(mapped: Any) -> None:
    """Override safety: a house-ruled mouther refuses with its certification
    whether or not a map would contradict the list; the map adds no path."""
    from tests.pipeline.rpg.test_m1_reactcert_certification import _house_ruled

    sheet, ruled = _veteran(), _house_ruled(_mob(MOUTHER, hp=100))
    kinds = []
    for placement in (_placed((sheet, (0, 0)), (ruled, (4, 0))), None):
        mapped(placement)
        kinds.append(_caught(lambda: _turn_start(sheet, ruled)).kind)
    assert kinds == [RefusalKind.INCOMPATIBLE_CERTIFICATION] * 2, kinds


def test_an_interrupted_move_reads_no_map(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Turn whose move triggers a Reaction (an Opportunity Attack or a
    creature's Ready) rolls mid-move, not where the landed map shows: the
    pass hands :meth:`prepare_turn` no placement."""
    from types import SimpleNamespace

    from afterworlds.pipeline.rpg import reactions

    seen: list[Any] = []

    class _Stop(Exception):
        pass

    def prepare(self: Any, *_a: Any, **kw: Any) -> Any:
        seen.append(kw.get("placement"))
        raise _Stop

    monkeypatch.setattr(RpgAdjudicationPassService, "prepare_turn", prepare)
    monkeypatch.setattr(reactions, "decisions", lambda proposals, *_a: proposals)
    sheet = _veteran()
    placement = _placed((sheet, (0, 0)))
    for triggers in ((), (SimpleNamespace(trigger_id="t1"),)):
        with pytest.raises(_Stop):
            RpgAdjudicationPassService(adapter=D20RulesSystemAdapter()).adjudicate(
                _make_assembled(),
                _make_session(DiceHandling.AI_ROLLS),
                sheet,
                _low_dice(),
                provider=_FakeProvider(
                    [_edge(sheet).model_dump(mode="json", exclude_none=True)]
                ),
                story_id=_STORY_ID,
                originating_turn_id=_TURN_ID,
                triggers=triggers,  # type: ignore[arg-type]
                placement=placement,
            )
    assert seen == [placement, None]


def test_a_stale_token_authorizes_nothing(mapped: Any) -> None:
    """The mouther's token marked stale (an earlier operation can move it):
    nothing is judged, and the ``[]`` stands exactly as with no map."""
    sheet, mouther = _veteran(), _mob(MOUTHER, hp=100)
    placed = _placed((sheet, (0, 0)), (mouther, (4, 0)))
    mapped(placed.without([_key(mouther)]))
    _turn_start(sheet, mouther)


def test_the_service_marks_moved_tokens_stale() -> None:
    """A Push makes its target's token stale for every later operation; a
    creature's move its mover's."""
    sheet, wolf = _veteran(), _mob(WOLF)
    push = _proposal(wolf, CLUB)
    assert push.weapon_attack is not None
    push = push.model_copy(
        update={"weapon_attack": push.weapon_attack.model_copy(update={"push_ft": 10})}
    )
    service = RpgAdjudicationPassService(adapter=D20RulesSystemAdapter())
    placement = _placed((sheet, (0, 0)), (wolf, (1, 0)))
    first, second = service._placements(placement, [push, push], {}, 0)
    assert first is not None and second is not None
    assert first.feet(sheet, wolf) == 5
    assert second.feet(sheet, wolf) is None
    assert service._placements(None, [push], {}, 0) == [None]


# ---------------------------------------------------------------------------
# Burst of Ingenuity: 30 feet
# ---------------------------------------------------------------------------


def _sphinx() -> TurnCreature:
    return _mob(burst.SPHINX_OF_WONDER, hp=24)


def _burst(
    holder: TurnCreature,
    rollers: list[tuple[TurnSubject, tuple[int, int] | None]],
    in_range: tuple[TurnSubject, ...] | None,
    covered: dict[str, frozenset[tuple[str, str]]] | None = None,
    *,
    refused: tuple[str, ...] = (),
    hidden: bool = False,
    unseen: frozenset[str] = frozenset(),
) -> None:
    tokens = (
        _token(holder, (0, 0), hidden=hidden),
        *(_token(s, q) for s, q in rollers if s is not holder),
    )
    aura_reach.check_burst(
        [holder],
        {_key(s) for s, _ in rollers},
        None if in_range is None else tuple(_ref(s) for s in in_range),
        covered,
        {_key(s): s for s in (holder, *(s for s, _ in rollers))},
        _placement(_snap(*tokens), unseen),
        refused,
    )


def test_bursts_stated_range_is_checked_on_the_map() -> None:
    sphinx, wolf = _sphinx(), _mob(WOLF)
    _contradicted(lambda: _burst(sphinx, [(wolf, (6, 0))], ()))  # [] at 30 ft
    _burst(sphinx, [(wolf, (7, 0))], ())  # [] at 35 ft: right
    _contradicted(lambda: _burst(sphinx, [(wolf, (7, 0))], (sphinx,)))  # named, far
    _burst(sphinx, [(wolf, (6, 0))], (sphinx,))  # named, near: the hold's
    _burst(sphinx, [(wolf, None)], ())  # coarse: the GameMaster stands
    _burst(sphinx, [(wolf, (6, 0))], None)  # unstated: asked by bearing_on


def test_a_named_sphinx_needs_only_one_roller_in_range() -> None:
    sphinx, wolf, other = _sphinx(), _mob(WOLF), _mob(WOLF)
    _burst(sphinx, [(wolf, (2, 0)), (other, (19, 0))], (sphinx,))
    # Omitted, yet one roller is within 30 feet: contradicted.
    _contradicted(lambda: _burst(sphinx, [(wolf, (2, 0)), (other, (19, 0))], ()))


def test_the_sphinxs_own_roll_needs_no_range() -> None:
    sphinx = _sphinx()
    _burst(sphinx, [(sphinx, (0, 0))], ())
    _burst(sphinx, [(sphinx, (0, 0))], (sphinx,))


def test_per_roller_coverage_is_checked_roller_by_roller() -> None:
    sphinx, near, far = _sphinx(), _mob(WOLF), _mob(WOLF)
    rollers = [(near, (2, 0)), (far, (19, 0))]
    hid = str(sphinx.subject_id)
    _burst(sphinx, rollers, (), {hid: frozenset({_key(near)})})
    _contradicted(lambda: _burst(sphinx, rollers, (), {hid: frozenset({_key(far)})}))
    _contradicted(lambda: _burst(sphinx, rollers, (), {hid: frozenset()}))


def test_an_overridden_sphinx_is_left_to_its_certification() -> None:
    """A holder whose reads an override changed (``burst.standing``'s
    refusal) is judged by its certification where it bears, never by the
    map: no contradiction, and nothing lifted."""
    sphinx, wolf = _sphinx(), _mob(WOLF)
    _burst(sphinx, [(wolf, (6, 0))], (), refused=(str(sphinx.subject_id),))


def test_a_hidden_sphinx_refuses_without_disclosing_its_place() -> None:
    sphinx, wolf = _sphinx(), _mob(WOLF)
    _contradicted(
        lambda: _burst(sphinx, [(wolf, (6, 0))], (), hidden=True), hidden=True
    )


def test_an_unflagged_sphinx_or_roller_out_of_sight_is_not_disclosed() -> None:
    sphinx, wolf = _sphinx(), _mob(WOLF)
    for subject in (sphinx, wolf):
        unseen = frozenset({aura_reach.token_ref(subject)})
        _contradicted(
            lambda unseen=unseen: _burst(sphinx, [(wolf, (6, 0))], (), unseen=unseen),
            hidden=True,
        )


# ---------------------------------------------------------------------------
# Protection and Bound: held at any placement, contradicted beyond 60 feet
# ---------------------------------------------------------------------------


def _held(call: Any) -> None:
    refusal = _caught(call)
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    for word in ("guardian", "protection", "amulet", "wearer", "bound"):
        assert word not in refusal.detail.lower()


def test_a_named_guardian_is_held_wherever_the_map_places_it() -> None:
    """Protection has no typed reach (C27), so the map never lifts its
    hold: :func:`.hit_reactions.refuse` takes no placement."""
    victim, guardian = _mob(WOLF, hp=40), _mob(GUARDIAN, hp=142)

    def protects() -> None:
        hit_reactions.refuse(
            victim,
            _attacker(CLUB),
            ranged=False,
            damage_types=(None,),
            coordination=None,
            subjects=[victim, guardian],
            in_range=(_ref(guardian),),
        )

    _held(protects)


def test_a_delivered_swing_reads_the_guardian_on_the_map(mapped: Any) -> None:
    """The story's guardian (no proposal names it): named 10 or 60 feet from
    the wolf, the swing is held (Bound's 60 feet hold it, Protection's 5
    are not lifted); named 65 feet away, the map contradicts the naming;
    unnamed it rolls."""
    fighter, guardian = _fighter(), _mob(GUARDIAN, hp=142)
    victim = _mob(WOLF, hp=40)
    swing = _stating(_swing(victim), guardian)
    for col, outcome in ((2, "held"), (12, "held"), (13, "contradicted")):
        mapped(_placed((fighter, (0, 0)), (victim, (1, 0)), (guardian, (1 + col, 0))))
        call = lambda: _play(fighter, [swing], victim, stored=(guardian,))  # noqa: E731
        if outcome == "held":
            _held(call)
        else:
            _contradicted(call)
    mapped(_placed((fighter, (0, 0)), (victim, (1, 0)), (guardian, (19, 0))))
    plain = _stating(_swing(victim))
    assert _play(fighter, [plain], victim, stored=(guardian,)).roll.called


def test_protection_is_discovered_without_bounds_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Executing or retiring Bound (its table entry gone) must not silence
    Protection: the story's guardian is still read and the hit held. With
    Protection's table also emptied the hit rolls (controlled negative)."""
    monkeypatch.delitem(prose_holds.SHARED_DAMAGE, GUARDIAN)
    fighter, guardian = _fighter(), _mob(GUARDIAN, hp=142)
    victim = _mob(WOLF, hp=40)
    swing = _stating(_swing(victim), guardian)
    _held(lambda: _play(fighter, [swing], victim, stored=(guardian,)))
    monkeypatch.setattr(hit_reactions, "BYSTANDER", {})
    assert _play(fighter, [swing], victim, stored=(guardian,)).roll.called


def test_a_delivered_attack_reads_protection_from_the_storys_guardian(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production: the guardian is a story creature the Turn never names,
    found by the story read. With Bound's own hold bypassed (it fires first
    on the same naming), Protection refuses before any die; ``[]`` rolls."""
    monkeypatch.setattr(prose_holds, "check_shared_damage", lambda *_a, **_k: None)
    fighter, guardian = _fighter(), _mob(GUARDIAN, hp=142)
    victim = _mob(WOLF, hp=40)
    swing = _stating(_swing(victim), guardian)
    _held(lambda: _play(fighter, [swing], victim, stored=(guardian,)))
    plain = _stating(_swing(victim))
    assert _play(fighter, [plain], victim, stored=(guardian,)).roll.called


def test_protections_roster_and_staleness_reads_survive_without_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With Bound's table entry gone (executed or retired), the guardian is
    still a roster holder (read from the encounter, a known name in a shared
    list) and a move still makes its stated range stale. Controlled
    negative: with Protection's table also emptied, both reads drop it."""
    guardian = _mob(GUARDIAN, hp=142)
    key = ("creature", str(guardian.subject_id))
    monkeypatch.delitem(prose_holds.SHARED_DAMAGE, GUARDIAN)
    assert prose_holds.roster_holder(guardian)
    assert prose_holds.shared_in_range([guardian]) == {key}
    monkeypatch.setattr(hit_reactions, "BYSTANDER", {})
    assert not prose_holds.roster_holder(guardian)
    assert prose_holds.shared_in_range([guardian]) == set()


# ---------------------------------------------------------------------------
# Protective Magic: projected conditions do not silence it
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", sorted(prose_holds.HIT_REACTIONS))
def test_a_projected_incapacitation_keeps_protective_magic_held(template: str) -> None:
    caster = _mob(template, hp=300)
    with pytest.raises(AdjudicationRefusal) as caught:
        prose_holds.refuse_hit_reaction(_with(caster, projected=True), False)
    assert "Protective Magic" in caught.value.detail
    prose_holds.refuse_hit_reaction(_with(caster, projected=False), False)


def test_an_attack_on_a_mage_whose_incapacitation_is_only_projected_is_held() -> None:
    """Through the adapter's attack check: a projected Incapacitated (an
    earlier operation that may not land) is held; a recorded one rolls."""
    attacker = _attacker(CLUB)
    mage = _mob(MAGE, hp=300)
    adapter = D20RulesSystemAdapter()

    def check(subject: TurnCreature) -> None:
        subjects: dict[tuple[str, str], TurnSubject] = {
            ("creature", str(subject.subject_id)): subject
        }
        adapter.require_supported(_proposal(subject, CLUB), attacker, subjects)

    for held in (_with(mage, projected=True), mage):
        refusal = _caught(lambda held=held: check(held))
        assert "Protective Magic" in refusal.detail, refusal
    check(_with(mage, projected=False))


def test_reading_projected_conditions_is_what_silenced_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: reading the projection (the old behaviour)
    silences Protective Magic on a projected Incapacitated."""
    monkeypatch.setattr(hit_reactions, "_settled", lambda subject: subject)
    prose_holds.refuse_hit_reaction(_with(_mob(MAGE, hp=300), projected=True), False)
