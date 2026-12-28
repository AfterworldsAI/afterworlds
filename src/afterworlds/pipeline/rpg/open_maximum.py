"""No consequential result read from a Hit Point maximum that an unrecorded
increase may still raise -- CRD Issue 15d (#231) M1 AC2 ("for an existing
character with missing provenance, request the needed evidence or choice
before the affected operation").

A legacy sheet can hold an open background or feat increase that may go to
Constitution below its typed cap (20, or 30 for an Epic Boon;
:mod:`.open_increases` refuses such a read of Constitution itself). "When
your Constitution modifier increases by 1, your Hit Point maximum increases
by 1 for each level you have attained"
(``character-creation.md``:810). The stored maximum (ADR-0003, the only
maximum play reads) is then the least the maximum can be, not the maximum.
Play never substitutes another value. Where an outcome the source fixes would
differ within that range, the operation is refused before any die, naming
the sheet choice. Every other operation reads the stored maximum as usual,
because its outcome is the same whichever increase is chosen:

* massive damage and damage at 0 Hit Points (``playing-the-game.md``:1219,
  :1239), when the hit's most could reach the stored effective maximum;
* Bloodied, "half its Hit Points or fewer" (``rules-glossary.md``:269), when
  the answer differs within the range;
* a Long Rest's full restoration (``rules-glossary.md``:1035). Heroic
  Rally and Relentless Rage, the other capped healing
  (``playing-the-game.md``:1205), already refuse on their own Constitution
  reads;
* "missing Hit Points", when the stored maximum is full.

Nothing here writes. Current Hit Points stay distinct from the maximum. The
sheet repair asks for the same choice before it lowers the maximum, or holds
a reduction for the GameMaster (``services.rpg_sheet``).
"""

from __future__ import annotations

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.open_increases import refuse_open_increase
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "before_damage",
    "holds",
    "refuse",
    "refuse_bloodied_read",
    "refuse_missing_read",
    "rise",
    "unanswered_death",
]

_CON = AbilityScore.CONSTITUTION


def rise(index: AuthorityIndex, state: Dnd5eCharacterState) -> int | None:
    """The most the open increases could add to *state*'s maximum: ``0``
    when none can reach Constitution or move its modifier past each one's
    typed cap, ``None`` when an increase's pattern or cap is untyped, or the
    sheet cannot be read (unknown)."""
    # Lazy: feat_legality reaches checks, which reads open_increases.
    from afterworlds.pipeline.rpg import feat_legality

    try:
        opened = [
            i for i in feat_legality.open_increases(index, state) if i.most(_CON) != 0
        ]
        if not opened:
            return 0
        score, _ = grants.ability_score(index, state, _CON)
    except AdjudicationRefusal:
        return None  # unreadable: the increase may raise it (as open_increases)
    top = feat_legality.reach(opened, _CON, score)  # each capped, lowest first
    if top is None:
        return None
    steps = top // 2 - score // 2
    return steps * sum(c.level for c in state.classes or ())


def _rise(subject: TurnSubject) -> int | None:
    if not isinstance(subject, TurnCharacter) or subject.index is None:
        return 0
    return rise(subject.index, subject.stored.state)


def holds(subject: TurnSubject) -> bool:
    """Whether an open increase may raise *subject*'s maximum: a damage
    route then bounds its damage, and damage to it after an operation of the
    Turn that can damage it needs a later turn (``adapter.prose_held_targets``)."""
    return _rise(subject) != 0


def refuse(index: AuthorityIndex, state: Dnd5eCharacterState, what: str) -> None:
    """Refuse, naming the sheet choice, an operation whose outcome turns on
    the maximum the open increase may raise; *what* names that dependence,
    ending with "the Hit Point maximum"."""
    try:
        refuse_open_increase(index, state, _CON)
    except AdjudicationRefusal as exc:
        raise AdjudicationRefusal(
            exc.kind, f"{exc.detail}: {what}, which a Constitution increase raises"
        ) from None
    raise AssertionError("an increase that may raise the maximum names its choice")


def _effective(subject: TurnSubject) -> tuple[int, int]:
    hp = subject.stored.state.hit_points
    assert hp is not None  # noqa: S101 - callers read it
    return hp.current, hp.maximum - (hp.maximum_reduction or 0)


def _refuse(subject: TurnSubject, what: str) -> None:
    assert isinstance(subject, TurnCharacter)  # noqa: S101 - _rise checked
    assert subject.index is not None  # noqa: S101
    refuse(subject.index, subject.stored.state, what)


def before_damage(target: TurnSubject, most: int | None, kills_at_zero: bool) -> None:
    """Before any die: refuse damage of at most *most* (``None``: unknown)
    that could kill *target* by its maximum, the stored one being the least
    it can be. Death by the maximum is monotone, so damage that cannot reach
    the stored maximum cannot reach a raised one."""
    if _rise(target) == 0:
        return
    hp = target.stored.state.hit_points
    assert hp is not None  # noqa: S101 - the damage preflight checked
    current, maximum = _effective(target)
    if current > 0 and kills_at_zero:
        return  # the attack's own clause kills at 0, whatever the maximum
    above = current + (hp.temporary or 0) if current > 0 else 0
    if most is None or most - above >= maximum:
        _refuse(target, "this damage can reach the Hit Point maximum")


def unanswered_death(target: TurnSubject) -> None:
    """The resolution backstop: a death by the maximum the preflight could
    not rule out (as ``orc.unanswered``)."""
    if _rise(target) != 0:
        _refuse(target, "this death turns on the Hit Point maximum")


def refuse_bloodied_read(subject: TurnSubject) -> None:
    """Refuse a read of *subject*'s Bloodied that a raised maximum could
    change."""
    raised = _rise(subject)
    if raised == 0 or subject.stored.state.hit_points is None:
        return
    current, maximum = _effective(subject)
    if 2 * current > maximum and (raised is None or 2 * current <= maximum + raised):
        _refuse(
            subject, "whether the character is Bloodied turns on the Hit Point maximum"
        )


def refuse_missing_read(subject: TurnSubject) -> None:
    """Refuse a read of whether *subject* is missing Hit Points that a raised
    maximum could change: it is at its stored maximum."""
    if _rise(subject) == 0 or subject.stored.state.hit_points is None:
        return
    current, maximum = _effective(subject)
    if current >= maximum:
        _refuse(subject, "missing Hit Points turns on the Hit Point maximum")
