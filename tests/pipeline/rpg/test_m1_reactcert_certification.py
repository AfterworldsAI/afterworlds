"""CRD Issue 15d (#231) M1 creature reactions: what the batch's new reads rest
on is certified, set under manifest ``15b-manifest-20`` and adapter
``15b-d20-28`` (``review-15d-m1/m1-reactcert/``); the C27 Reaction choices
add the timing and Ready rules on top (``test_c27_certification``).

* **Shared rule.** Burst of Ingenuity lets a check, save or Initiative roll
  while the Sphinx of Wonder's Reaction is spent. That rests on the Reaction
  rule (``glossary.reaction/reaction``), so the nine operations whose rollers
  it reads now govern it; the operations that roll no check or save beside it
  do not (over-refusal control). An override of it refuses a check beside a
  spent sphinx before any die; on the source the same check rolls.
* **Per-subject templates.** Each new hold reads its holder's template
  through the certified read (``defense.template``), so an override of the
  template refuses before any die, on the path that would otherwise play
  silently: a Knight whose Reaction is spent, a jelly below Split's 10 Hit
  Points, a Shield Guardian stated out of range, a Marilith whose Reaction was
  spent this turn. A sphinx whose template is overridden is never read as
  spent: a roll it bears on refuses with ``INCOMPATIBLE_CERTIFICATION``.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.pipeline.rpg import burst, capability, prose_holds
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnSubject
from tests.pipeline.rpg import test_burst_of_ingenuity as b
from tests.pipeline.rpg import test_m1_reactive as reactive
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_m1_hit_reactions import CLUB, GUARDIAN, KNIGHT, _foe
from tests.pipeline.rpg.test_m1_playability import _reaction_taken
from tests.pipeline.rpg.test_m1_split import HANDAXE, _ooze
from tests.pipeline.rpg.test_prose_holds import _roster, _stating
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
)
from tests.services.dnd5e_state.builders import real_index

REACTION = ("glossary.reaction", "reaction")
#: The operations whose check, save or Initiative rollers Burst reads
#: (``burst.rollers``) and which did not govern the Reaction rule before.
ROLLING = {
    Operation.FIXED_DC_CHECK,
    Operation.DIFFICULTY_CHECK,
    Operation.TOOL_CHECK,
    Operation.INITIATIVE,
    Operation.STABILIZE,
    Operation.CONTEST,
    Operation.START_ENCOUNTER,
    Operation.JOIN_ENCOUNTER,
    Operation.BEGIN_TURN,
}
#: Executable operations with no check or save Burst could answer and no
#: other Reaction read: they must not govern it (over-refusal control).
NOT_ROLLING = {
    Operation.DEATH_SAVING_THROW,
    Operation.STABLE_RECOVERY,
    Operation.KNOCKOUT_RECOVERY,
    Operation.END_TURN,
    Operation.CREATURE_SPECIES,
    Operation.END_ENCOUNTER,
    Operation.LEAVE_ENCOUNTER,
    Operation.RAGE,
    Operation.REST,
}


def _changed_reaction(index: AuthorityIndex) -> AuthorityIndex:
    return _with_component(index, *REACTION, supplied_by_override_id="house-rule")


def _house_ruled(subject: Any) -> Any:
    """*subject* with every component of its template an override's."""
    index, template = subject.index, subject.stored.state.template_record_key
    for c in index.records[template].components:
        index = _with_component(
            index, template, c.semantic_key, supplied_by_override_id="house-rule"
        )
    return dataclasses.replace(subject, index=index)


def _incompatible(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION, caught.value
    return caught.value


# ---------------------------------------------------------------------------
# The Reaction rule Burst of Ingenuity's spent read rests on
# ---------------------------------------------------------------------------


def test_the_rolling_operations_govern_the_reaction_rule_and_no_others() -> None:
    index = real_index()
    executable = {
        op
        for op, c in capability.MANIFEST.items()
        if c.status is capability.CapabilityStatus.EXECUTABLE
    }
    assert executable >= ROLLING | NOT_ROLLING
    for operation in ROLLING:
        assert REACTION in set(capability._governing(index, operation)), operation
    for operation in NOT_ROLLING:
        assert REACTION not in set(capability._governing(index, operation)), operation
    # The routes whose savers it also reads governed it already.
    for operation in (
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.CREATURE_SAVE_EFFECT,
    ):
        assert REACTION in set(capability._governing(index, operation)), operation


def test_every_pin_matches_and_an_override_refuses_only_the_governing() -> None:
    index = real_index()
    changed = _changed_reaction(index)
    for operation in ROLLING - {Operation.CONTEST}:  # contest is read with S1
        assert capability.certify(operation, index).fingerprint == (
            capability.MANIFEST[operation].fingerprint
        )
        _incompatible(lambda op=operation: capability.certify(op, changed))
    for operation in NOT_ROLLING:
        capability.certify(operation, changed)  # the override lands unread


def _spent_sphinx_climb(sheet: Any) -> Any:
    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    spent = b._spent_reaction(_roster(fighter, sphinx, begun=fighter), sphinx)
    climb = _stating(b.CLIMB, sphinx)  # named within 30 feet
    return b._play(sheet or fighter, [climb], stored=(sphinx,), document=spent)


def test_a_check_beside_a_spent_sphinx_refuses_a_house_ruled_reaction() -> None:
    """On the source the spent sphinx cannot answer, and the named check
    rolls; with the Reaction rule overridden the same check refuses before
    any die (the controlled negative: before ``-20`` it rolled)."""
    assert _spent_sphinx_climb(None).roll.called
    fighter = b._fighter()
    assert fighter.index is not None
    ruled = dataclasses.replace(fighter, index=_changed_reaction(fighter.index))
    _incompatible(lambda: _spent_sphinx_climb(ruled))


# ---------------------------------------------------------------------------
# Per-subject templates, on the paths that play silently
# ---------------------------------------------------------------------------


def test_a_knight_whose_reaction_is_spent_refuses_a_house_ruled_template() -> None:
    attacker = _attacker(CLUB)
    knight = _foe(KNIGHT)
    document = _reaction_taken(attacker, knight)

    def run(foe: Any) -> Any:
        return D20RulesSystemAdapter().resolve_roll(
            _proposal(foe, CLUB),
            attacker,
            None,
            _dice((19,), (3,)),
            gm_cheating=False,
            subjects={("creature", str(foe.subject_id)): foe},
            coordination=document,
        )

    assert run(knight) is not None
    _incompatible(lambda: run(_house_ruled(knight)))


def test_a_jelly_below_split_refuses_a_house_ruled_template() -> None:
    """9 Hit Points: Split cannot answer, so the Handaxe plays; overridden,
    the jelly's template refuses on the weapon and the creature routes."""
    attacker = _attacker(HANDAXE)
    jelly = _ooze(9)
    assert _run(attacker, jelly, _proposal(jelly, HANDAXE), _dice((15,), (3,)))
    ruled = _house_ruled(jelly)
    _incompatible(
        lambda: D20RulesSystemAdapter().require_supported(
            _proposal(ruled, HANDAXE),
            attacker,
            {("creature", str(ruled.subject_id)): ruled},
        )
    )
    from tests.pipeline.rpg.test_m1_hit_reactions import _scout_attack

    scout, bite = _scout_attack(ruled, "Shortsword")
    subjects = {("creature", str(c.subject_id)): c for c in (scout, ruled)}
    _incompatible(
        lambda: D20RulesSystemAdapter().require_supported(bite, _attacker(), subjects)
    )


def test_a_guardian_stated_out_of_range_refuses_a_house_ruled_template(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bystander's template is read by Protection alone (Bound
    bypassed): stated empty, the hit is checked on the source, and refuses
    with the guardian's template overridden."""
    monkeypatch.setattr(prose_holds, "SHARED_DAMAGE", {})
    attacker, wolf = _attacker(CLUB), _creature("animals.wolf", hp=40)

    def check(guardian: TurnSubject) -> None:
        subjects = {("creature", str(s.subject_id)): s for s in (wolf, guardian)}
        D20RulesSystemAdapter().require_supported(
            _stating(_proposal(wolf, CLUB)), attacker, subjects
        )

    guardian = _foe(GUARDIAN)
    check(guardian)
    _incompatible(lambda: check(_house_ruled(guardian)))


def test_a_marilith_spent_this_turn_refuses_a_house_ruled_template() -> None:
    """Spent in the active turn, its trigger is passed over on the source;
    that rests on its Reactive, read from its certified template."""
    marilith = _creature(reactive.MARILITH, hp=200)
    document = reactive._fight(marilith, spent="this_turn")
    assert reactive._triggers(marilith, document) == ()
    ruled = _house_ruled(marilith)
    _incompatible(lambda: reactive._triggers(ruled, document))


def test_a_falls_save_beside_a_spent_sphinx_certifies_only_the_reaction_rule() -> None:
    """The fall's save beside a spent sphinx in range rolls on the source by
    certifying ``slow_fall_reaction``, the same single Reaction rule (no new
    set or pin); with that rule overridden it refuses before the save. Out of
    range it reads nothing, so the override lands (over-refusal control)."""
    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    spent = b._spent_reaction(_roster(fighter, sphinx, begun=fighter), sphinx)
    assert capability.FALL_RULES["slow_fall_reaction"] == (REACTION,)

    def tokens(square: tuple[int, int]) -> list[Any]:
        return [
            b._token(f"character:{fighter.sheet_id}", (0, 0)),
            b._token(f"creature:{sphinx.subject_id}", square),
        ]

    burst.fall([sphinx], fighter, tokens((1, 0)), spent)
    assert fighter.index is not None
    ruled = dataclasses.replace(fighter, index=_changed_reaction(fighter.index))
    _incompatible(lambda: burst.fall([sphinx], ruled, tokens((1, 0)), spent))
    burst.fall([sphinx], ruled, tokens((7, 0)), spent)  # 35 feet


def test_a_house_ruled_sphinx_is_never_read_as_spent() -> None:
    """Both uses recorded spent: the named check rolls on the source. With
    the sphinx's template overridden, its uses rest on an uncertified record,
    so the named check refuses before any die with that certification
    (``burst.standing``), naming no holder; stated out of range, the roll
    does not rest on it and rolls (over-refusal control)."""
    fighter, sphinx = b._fighter(), b._sphinx(spent=2)
    climb = _stating(b.CLIMB, sphinx)
    assert b._play(fighter, [climb], stored=(sphinx,)).roll.called
    ruled = _house_ruled(sphinx)
    refusal = _incompatible(lambda: b._play(fighter, [climb], stored=(ruled,)))
    assert refusal.detail == burst._RULED  # noqa: SLF001
    b._undisclosed(refusal, ruled)
    assert b._play(fighter, [_stating(b.CLIMB)], stored=(ruled,)).roll.called
