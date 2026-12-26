"""Initiative under Burst of Ingenuity (CRD Issue 15d, #231 M1, C27).

*"Trigger: The sphinx or another creature within 30 feet makes an ability
check or a saving throw. Response: The sphinx adds 2 to the roll."*
(``monsters-A-Z.md``:15976). Initiative is a Dexterity check
(``playing-the-game.md``:891), so Burst answers it. These cases resolve
``start_encounter`` and ``join_encounter`` through the adapter on a real
:class:`SequenceDice`, the responder bound from the sphinx's own certified
C27 fact (:func:`.reaction_choices.responder`), exactly as the service binds
it once its preflight admits the roll (``service._answering``, lead-owned).
The order then reads the answered totals: highest first, ties in the
GameMaster's tie order, a shared roll's members on one total.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    CreaturePresence,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import burst, damage, encounters, reaction_choices
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.models import (
    GameMasterDecisionRequired,
    PlayerInputRequired,
)
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.rpg.test_burst_of_ingenuity import _familiar, _sphinx
from tests.pipeline.rpg.test_encounters import _fight, _join, _key, _start
from tests.pipeline.rpg.test_prose_holds import _mob
from tests.pipeline.rpg.test_shared_damage import _fighter

WOLF = "animals.wolf"
#: Words that would disclose the holder or its trait on a player surface.
_DISCLOSING = ("sphinx", "burst", "ingenuity", "wonder", "reaction", "+2")


class _Backend:
    """One face per die drawn, in order; counts what it drew."""

    def __init__(self, *faces: int) -> None:
        self.faces, self.calls = list(faces), 0

    def roll(self, expression: str) -> DiceResult:
        self.calls += 1
        face = self.faces.pop(0)
        raw = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=face)


def _responder(
    holder: Any,
    rollers: set[tuple[str, str]],
    chooser: tuple[str, str] | None = None,
) -> reaction_choices.Responder:
    """*holder*'s responder from its own bound C27 fact, answering *rollers*
    (its own key is added: its own roll needs no range)."""
    plan = reaction_choices.Answering(
        _key(holder), frozenset(rollers | {_key(holder)}), chooser, per_roller=True
    )
    return reaction_choices.responder(holder, plan)


def _run(
    actor: Any,
    proposal: RollProposal,
    subjects: tuple[Any, ...],
    faces: tuple[int, ...],
    responders: tuple[reaction_choices.Responder, ...],
    answers: tuple[str, ...] = (),
    document: TurnCoordination | None = None,
    hidden: bool = False,
) -> dict[str, Any]:
    """Resolve *proposal* on sequence dice: each GameMaster question is
    answered with the next of *answers* (``take`` or ``decline``) and the run
    restarted on its own dice, as the service does (15b-44)."""
    backend = _Backend(*faces)
    left = list(answers)
    asked: list[dict[str, Any]] = []
    by_key = {_key(s): s for s in subjects}

    def fresh(**kw: Any) -> SequenceDice:
        dice = SequenceDice(
            backend=backend,
            sequence_id=uuid4(),
            actor=_key(actor),
            player_rolls=False,
            gamemaster=True,
            **kw,
        )
        dice.holders, dice.responders = {}, responders
        return dice

    dice = fresh()
    while True:
        try:
            with dice.operation(0, hidden):
                record = D20RulesSystemAdapter().resolve_roll(
                    proposal, actor, None, dice, False, by_key, document
                )
            break
        except GameMasterDecisionRequired as needed:
            snapshot, op, index = needed.decision
            asked.append(needed.question or {})
            answer = left.pop(0)
            option = (
                reaction_choices.DECLINE
                if answer == "decline"
                else next(
                    o.option_id
                    for o in snapshot.options
                    if o.option_id.startswith("take:")
                )
            )
            dice = dice.restarted(AcceptedDecision(snapshot, option, op, index))
            dice.holders, dice.responders = {}, responders
    assert not left, left
    record = dice.claim_reactions(record, 0)
    dice.unclaimed()
    return {
        "record": record,
        "asked": asked,
        "drawn": backend.calls,
        "rolls": json.loads(record.modifiers_json)["rolls"],
        "order": [
            ((p.subject.kind, str(p.subject.subject_id)), p.total)
            for p in record.encounter_event.order
        ],
    }


def _asked_rollers(out: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (q["roll"]["roller"]["kind"], q["roll"]["roller"]["subject_id"])
        for q in out["asked"]
    ]


def _undisclosed(record: Any) -> None:
    summary = D20RulesSystemAdapter().to_writer_view(record).player_facing_summary
    lowered = (summary or "").lower()
    for word in _DISCLOSING:
        assert word not in lowered, summary


# ---------------------------------------------------------------------------
# Its own Initiative: no range needed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("answer", ["take", "decline"])
def test_the_sphinxs_own_initiative_is_decided_and_the_order_reads_it(
    answer: str,
) -> None:
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    # Read the modifiers from a run nobody answers, so the faces below are
    # chosen to put the sphinx one behind the fighter as rolled.
    probe = _run(fighter, _start([fighter, sphinx]), (sphinx,), (10, 10), ())
    mods = {r["members"][0]["subject_id"]: r["modifier"] for r in probe["rolls"]}
    fighter_face = 10
    sphinx_face = (
        fighter_face + mods[str(fighter.subject_id)] - 1 - mods[str(sphinx.subject_id)]
    )
    assert 1 <= sphinx_face <= 20
    out = _run(
        fighter,
        _start([fighter, sphinx]),
        (sphinx,),
        (fighter_face, sphinx_face),
        (_responder(sphinx, set()),),
        answers=(answer,),
    )
    # Asked once, on its own die (the fighter's roll is out of its range).
    assert _asked_rollers(out) == [_key(sphinx)] and out["drawn"] == 2
    fighter_total = fighter_face + mods[str(fighter.subject_id)]
    record = out["record"]
    sphinx_roll = out["rolls"][1]
    if answer == "take":
        assert out["order"] == [
            (_key(sphinx), fighter_total + 1),
            (_key(fighter), fighter_total),
        ]
        assert sphinx_roll["reaction"] == 2
        assert (
            sphinx_roll["total"] == sphinx_roll["chosen"] + sphinx_roll["modifier"] + 2
        )
        assert [str(r.subject_id) for r in record.reactions_taken] == [
            str(sphinx.subject_id)
        ]
        [spend] = [e for e in record.sheet_effects if e.subject_id == sphinx.subject_id]
        assert spend.target == "usage_counter"
        [taken] = json.loads(record.modifiers_json)["reactions"]
        assert (taken["added"], taken["chooser"]) == (2, "gamemaster")
    else:
        assert out["order"] == [
            (_key(fighter), fighter_total),
            (_key(sphinx), fighter_total - 1),
        ]
        assert "reaction" not in sphinx_roll  # the payload as logged before
        assert record.reactions_taken == () and "reactions" not in json.loads(
            record.modifiers_json
        )
    # The shown totals are the order's, and nothing names the holder.
    shown = {r["members"][0]["subject_id"]: r["total"] for r in out["rolls"]}
    assert {k[1]: t for k, t in out["order"]} == shown
    _undisclosed(record)


@pytest.mark.parametrize("first", ["sphinx", "fighter"])
def test_a_tie_the_bonus_makes_follows_the_tie_order(first: str) -> None:
    """Two short of the fighter as rolled; +2 ties them, and the GameMaster's
    tie order (which names everyone) settles it."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    probe = _run(fighter, _start([fighter, sphinx]), (sphinx,), (10, 10), ())
    mods = {r["members"][0]["subject_id"]: r["modifier"] for r in probe["rolls"]}
    face = 10 + mods[str(fighter.subject_id)] - 2 - mods[str(sphinx.subject_id)]
    order = [sphinx, fighter] if first == "sphinx" else [fighter, sphinx]
    out = _run(
        fighter,
        _start([fighter, sphinx], tie_order=order),
        (sphinx,),
        (10, face),
        (_responder(sphinx, set()),),
        answers=("take",),
    )
    assert [k for k, _ in out["order"]] == [_key(s) for s in order]
    assert len({t for _, t in out["order"]}) == 1


def test_a_surprised_sphinx_still_answers_its_disadvantaged_roll() -> None:
    """5.2.1 surprise gives Disadvantage only (``playing-the-game.md``:893):
    the lower die stands, then the sphinx may still take its Reaction."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    out = _run(
        fighter,
        _start([fighter, sphinx], surprised=[sphinx]),
        (sphinx,),
        (10, 7),
        (_responder(sphinx, set()),),
        answers=("take",),
    )
    roll = out["rolls"][1]
    assert roll["expression"] == "2d20kl1" and roll["surprised"]
    assert roll["total"] == 7 + roll["modifier"] + 2 and out["asked"][0]["roll"][
        "d20"
    ] == [7, 7]


# ---------------------------------------------------------------------------
# Others' Initiative: per-roller range, asked in turn until it takes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answers", "taken"),
    [
        (("take",), 0),
        (("decline", "take"), 1),
        (("decline", "decline", "decline"), None),
    ],
)
def test_each_covered_roll_is_asked_in_turn_until_the_take(
    answers: tuple[str, ...], taken: int | None
) -> None:
    """The sphinx is within 30 feet of the fighter and the first wolf, not
    the second (a lone wolf of a different roll: surprised). Asked on the
    fighter's, then the wolf's, then its own roll, until it takes; the
    uncovered wolf is never asked; only the taken roll moves."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    near, far = _mob(WOLF, hp=40), _mob(WOLF, hp=40)
    proposal = _start([fighter, near, far, sphinx], surprised=[far])
    responder = _responder(sphinx, {_key(fighter), _key(near)})
    faces = (9, 9, 9, 9)
    out = _run(fighter, proposal, (near, far, sphinx), faces, (responder,), answers)
    plain = _run(fighter, proposal, (near, far, sphinx), faces, ())
    covered = [_key(fighter), _key(near), _key(sphinx)]
    assert _asked_rollers(out) == covered[: len(answers)]
    assert _key(far) not in _asked_rollers(out)
    took = None if taken is None else covered[taken]
    for got, base in zip(out["rolls"], plain["rolls"], strict=True):
        moved = got["total"] - base["total"]
        assert moved == (2 if _key_of(got) == took else 0), got
    assert len(out["record"].reactions_taken) == (0 if taken is None else 1)


def _key_of(roll: dict[str, Any]) -> tuple[str, str]:
    m = roll["members"][0]
    return m["kind"], m["subject_id"]


# ---------------------------------------------------------------------------
# A shared roll: identical creatures keep one total
# ---------------------------------------------------------------------------


def test_a_shared_roll_is_answered_for_every_member_through_any_member() -> None:
    """Three identical wolves share one roll whose request names the first.
    The sphinx in range of the third answers that roll once
    (:func:`.burst.shared_rolls` widens its rollers to the group), and
    all three take the same total. Controlled negative: unwidened, the take
    on a non-representative member is silently never asked."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    wolves = [_mob(WOLF, hp=40) for _ in range(3)]
    proposal = _start([fighter, *wolves])
    groups = burst.shared_rolls(proposal, fighter, {_key(w): w for w in wolves})
    assert groups[_key(wolves[2])] == frozenset(_key(w) for w in wolves)
    assert groups[_key(fighter)] == frozenset({_key(fighter)})
    widened = _responder(sphinx, set(groups[_key(wolves[2])]))
    out = _run(fighter, proposal, (*wolves, sphinx), (10, 10), (widened,), ("take",))
    assert len(out["asked"]) == 1
    totals = {t for k, t in out["order"] if k != _key(fighter)}
    plain = _run(fighter, proposal, (*wolves, sphinx), (10, 10), ())
    base = {t for k, t in plain["order"] if k != _key(fighter)}
    assert len(totals) == 1 and totals == {next(iter(base)) + 2}
    unwidened = _responder(sphinx, {_key(wolves[2])})
    silent = _run(fighter, proposal, (*wolves, sphinx), (10, 10), (unwidened,))
    assert not silent["asked"]  # the wrong answer the widening prevents


def test_a_sphinx_sharing_a_roll_answers_it_as_its_own() -> None:
    """Two identical sphinxes share one roll named by the first: the second's
    own roll is that roll (Codex: own group when not the representative)."""
    fighter = _fighter()
    first, second = _sphinx(spent=0), _sphinx(spent=0)
    proposal = _start([fighter, first, second])
    subjects = {_key(s): s for s in (first, second)}
    group = burst.shared_rolls(proposal, fighter, subjects)[_key(second)]
    assert group == {_key(first), _key(second)}
    out = _run(
        fighter,
        proposal,
        (first, second),
        (10, 10),
        (_responder(second, set(group)),),
        ("take",),
    )
    [question] = out["asked"]
    assert question["holder"]["subject_id"] == str(second.subject_id)
    totals = {t for k, t in out["order"] if k != _key(fighter)}
    assert len(totals) == 1


def _through_service(
    fighter: Any,
    proposal: RollProposal,
    named: tuple[Any, ...],
    stored: tuple[Any, ...],
    answers: list[str],
) -> dict[str, Any]:
    """The real adjudication pass, its preflight binding the responders
    (``service._burst`` / ``_answering``, lead-owned), sequences on."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    return _choosing(fighter, [proposal], named, stored, TurnCoordination(), answers)


def _covering(proposal: RollProposal, holder: Any, *rollers: Any) -> RollProposal:
    from afterworlds.models.rpg import ReactionCoverage, SubjectRef

    def ref(s: Any) -> SubjectRef:
        kind, subject_id = _key(s)
        return SubjectRef.model_validate({"kind": kind, "subject_id": subject_id})

    stated = ReactionCoverage(holder=ref(holder), rollers=tuple(map(ref, rollers)))
    return proposal.model_copy(update={"reaction_coverage": (stated,)})


@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_bystander_covering_one_member_answers_the_groups_roll_in_play(
    answer: str,
) -> None:
    """Through the real preflight: a stored sphinx outside the fight, stated
    in range of the third wolf only (top-level ``reaction_coverage``), is
    asked once on the wolves' shared roll; a take moves all three wolves by 2
    and nothing else."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    wolves = [_mob(WOLF, hp=40) for _ in range(3)]
    start = _covering(_start([fighter, *wolves]), sphinx, wolves[2])
    out = _through_service(fighter, start, tuple(wolves), (sphinx,), [answer])
    base = _through_service(fighter, start, tuple(wolves), (sphinx,), ["decline"])
    assert len(out["asked"]) == 1 and str(wolves[0].subject_id) in out["asked"][0]
    [got], [was] = out["totals"], base["totals"]
    moved = [a - b for a, b in zip(got, was, strict=True)]
    took = 2 if answer == "take" else 0
    # _totals: the record's own total (0 for an entry), then the order's.
    assert sorted(moved) == [0, 0, took, took, took]


def test_two_sphinxes_sharing_a_roll_each_answer_it_in_play() -> None:
    """Two identical sphinxes share one Initiative roll; each may answer it as
    its own (lead28: Bursts stack, asked in a fixed order). Both take: +4 to
    the shared total."""
    fighter = _fighter()
    first, second = _sphinx(spent=0), _sphinx(spent=0)
    start = _start([fighter, first, second]).model_copy(update={"auras_in_range": ()})
    out = _through_service(fighter, start, (first, second), (), ["take", "take"])
    base = _through_service(fighter, start, (first, second), (), ["decline", "decline"])
    assert len(out["asked"]) == 2
    [got], [was] = out["totals"], base["totals"]
    assert sorted(a - b for a, b in zip(got, was, strict=True)) == [0, 0, 4, 4]


# ---------------------------------------------------------------------------
# Hidden rolls and who chooses
# ---------------------------------------------------------------------------


def test_a_gamemaster_sphinx_is_asked_on_a_hidden_start() -> None:
    """The GameMaster's choice is backend-only, so a hidden roll still asks
    it; nothing reaches the player's view of a hidden start."""
    from afterworlds.models.enums import RollVisibility

    fighter, sphinx = _fighter(), _sphinx(spent=0)
    start = _start([fighter, sphinx]).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    out = _run(
        fighter,
        start,
        (sphinx,),
        (10, 3),
        (_responder(sphinx, set()),),
        ("take",),
        hidden=True,
    )
    assert len(out["asked"]) == 1 and out["rolls"][1]["reaction"] == 2
    view = D20RulesSystemAdapter().to_writer_view(out["record"])
    assert "Initiative:" not in (view.player_facing_summary or "")
    _undisclosed(out["record"])


def test_the_sojourners_familiar_asks_on_a_shown_roll_and_never_on_a_hidden_one() -> (
    None
):
    """Owner policy: a hidden Initiative never asks; the use is kept. Shown,
    the Sojourner is asked with faces and the label only."""
    fighter = _fighter()
    familiar = _familiar(fighter, CreaturePresence.PRESENT)
    mine = ("character", str(fighter.subject_id))
    responder = _responder(familiar, {_key(fighter)}, chooser=mine)
    hidden = _run(
        fighter, _start([fighter]), (familiar,), (10,), (responder,), hidden=True
    )
    assert not hidden["asked"] and hidden["record"].reactions_taken == ()
    with pytest.raises(PlayerInputRequired) as paused:
        _run(fighter, _start([fighter]), (familiar,), (10,), (responder,))
    snapshot = paused.value.decision[0]
    assert snapshot.chooser == "sojourner" and "Initiative" in snapshot.prompt
    for word in ("DC", "total"):
        assert word not in snapshot.prompt, snapshot.prompt


# ---------------------------------------------------------------------------
# Joining a fight under way, and the Reaction it spends
# ---------------------------------------------------------------------------


def test_an_arriving_sphinx_is_ranked_on_its_answered_total() -> None:
    """A join at the start of a round: the sphinx's own Initiative, taken,
    ranks it among the standing totals, which keep their places."""
    fighter, wolf, sphinx = _fighter(), _mob(WOLF, hp=40), _sphinx(spent=0)
    under_way = _fight((fighter, 20), (wolf, 10))
    join = _join([sphinx], [fighter, sphinx, wolf])
    probe = _run(fighter, join, (wolf, sphinx), (1,), (), document=under_way)
    face = 10 - probe["rolls"][0]["modifier"]  # ties the wolf as rolled
    assert 1 <= face <= 20
    declined = _run(
        fighter,
        join,
        (wolf, sphinx),
        (face,),
        (_responder(sphinx, set()),),
        ("decline",),
        document=under_way,
    )
    taken = _run(
        fighter,
        join,
        (wolf, sphinx),
        (face,),
        (_responder(sphinx, set()),),
        ("take",),
        document=under_way,
    )
    # Declined: tied with the wolf, the tie order puts it ahead anyway.
    assert [t for _, t in declined["order"]] == [20, 10, 10]
    assert taken["order"] == [(_key(fighter), 20), (_key(sphinx), 12), (_key(wolf), 10)]
    assert taken["record"].encounter_event.kind == "join"


def test_a_sphinx_whose_reaction_is_spent_in_the_fight_is_not_able() -> None:
    """The take spends the Reaction where the fight tracks it: the start's
    event is applied first (orchestrator ``service.py``, ``encounter_event``
    before ``reactions_taken``), so the sphinx begins the fight spent with no
    turn active; its own turn regains it."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    out = _run(
        fighter,
        _start([fighter, sphinx], tie_order=[sphinx, fighter]),
        (sphinx,),
        (1, 20),
        (_responder(sphinx, set()),),
        ("take",),
    )
    document, _ = encounters.apply(TurnCoordination(), out["record"].encounter_event)
    holder = SubjectReference(kind="creature", subject_id=sphinx.subject_id)
    document, _ = coordination.react(document, holder)
    assert damage.reaction_gone(document, sphinx)
    assert document.encounter is not None
    assert document.encounter.order[0].subject == holder  # it acts first
    document, _ = coordination.apply_edge(
        document, "begin", holder, begun_this_turn=False
    )
    assert not damage.reaction_gone(document, sphinx)
