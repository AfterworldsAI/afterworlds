"""Orc Relentless Endurance (CRD Issue 15d, #231 M1, candidate C24).

``character-origins.md``:323: *"When you are reduced to 0 Hit Points but not
killed outright, you can drop to 1 Hit Point instead. Once you use this
trait, you can't do so again until you finish a Long Rest."*

* Typed (C24) as ``zero_hit_point_alternative {hit_points}`` beside
  ``uses_until_rest {uses, regained_on_finishing}``; read by family value, as
  :mod:`.champion` reads schema 36. Untyped (recorded C23) every earlier
  refusal stands unchanged: damage that could drop the Orc refuses before any
  die, and a drop on a route that did not offer it refuses at the seam.
* Its use is the character's ``usage_counters`` entry
  :data:`RELENTLESS_ENDURANCE` (maximum: the typed uses); a sheet without one
  never used it. A finished typed rest restores it (:func:`rest_reset`).
* "Not killed outright" is the Instant Death rules': massive damage, or an
  attack whose clause kills at 0, is never offered. Damage taken while
  already at 0 is no reduction to 0. Temporary Hit Points absorb first.
* The choice (:func:`relentless_endurance`) comes after Relentless Rage's
  (``damage.with_relentless_rage``): on Rage's failure or decline the Orc is
  still at 0 and may use this instead, so every outcome of either order stays
  reachable. Used, the drop's effects (and the Rage end the Unconscious
  brought) are replaced by Hit Points set to the typed amount.
* A shown drop asks the player. A hidden drop never asks: the standing
  preference decides (#231 Owner hidden-roll guidance, as Persistent Rage's
  Initiative); absent, as on every sheet today, it is saved and the drop
  stands (:func:`_hidden_choice`).
* A classed companion's use (#231 M2, OD-M2-1, K-06) is the GameMaster's,
  asked in the same adjudication, hidden or not: it holds no preference.
  A creature's attack, save effect or a Deflect redirect offers it where the
  Turn can ask (:func:`gm_asks`); elsewhere, and for an unregistered sheet,
  the pre-die hold stands. A companion bound as a monster dies outright at 0,
  so the trait is inapplicable to it (:func:`holds`).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import RestKind
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    GrantSource,
    UsageCounter,
)
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "DROP",
    "HIDDEN_PREFERENCE",
    "RELENTLESS_ENDURANCE",
    "USE",
    "asks",
    "before_damage",
    "gm_asks",
    "judged_on_hit_points",
    "judging",
    "relentless_endurance",
    "rest_reset",
    "unanswered",
]

_ORC = "character_origins.orc"
_COMPONENT = "relentless_endurance"
#: The trait, and its use's counter id.
RELENTLESS_ENDURANCE = f"{_ORC}/{_COMPONENT}"
USE, DROP = "relentless_endurance", "drop_to_0"
#: The standing hidden-drop preference's state field, set at setup, and the
#: value that uses the trait.
HIDDEN_PREFERENCE = "relentless_endurance_hidden_drop"
_USE_ON_HIDDEN = "use"
#: The effects a drop to 0 writes, which "drop to 1 Hit Point instead" undoes.
_DROP = frozenset({"current_hp", "unconscious", "death_state"})


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _value(v: object) -> object:
    return getattr(v, "value", v)


def holds(target: TurnSubject) -> bool:
    """Whether *target* is an Orc character (the trait is the species') whose
    drop to 0 the trait can answer. A classed companion the GameMaster bound
    as a monster dies at 0 (``playing-the-game.md``:1209-1215, Monster Death:
    Instant Death), which is being "killed outright": the trait never applies,
    so nothing holds or offers it (#231 M2 G1, Owner ruling 31 Dec 2026). The
    GameMaster's treat-as-character exception keeps it."""
    if not isinstance(target, TurnCharacter):
        return False
    treatment = target.zero_hit_point_treatment
    if treatment is not None and not treatment.as_character:
        return False
    species = target.stored.state.species
    return species is not None and species.record_key == _ORC


@dataclass(frozen=True)
class Terms:
    hit_points: int
    uses: int
    regained_on: frozenset[str]
    authority: str


def terms(index: AuthorityIndex) -> Terms | None:
    """The trait's typed terms, or ``None`` when untyped. A partial or
    unexpected shape refuses; an override of the species refuses."""
    component = index.component(_ORC, _COMPONENT)
    facts = component.facts if component is not None else ()

    def of(family: str) -> list[object]:
        return [
            ef for ef in facts if _value(getattr(ef.fact, "FAMILY", None)) == family
        ]

    alternative, limit = of("zero_hit_point_alternative"), of("uses_until_rest")
    if not alternative and not limit:
        return None
    assert component is not None  # noqa: S101 - facts found on it
    if (
        len(alternative) != 1
        or len(limit) != 1
        or any(
            getattr(ef, "qualifier", None) is not None for ef in (*alternative, *limit)
        )
        or component.applies_when
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RELENTLESS_ENDURANCE} is typed in a shape not executed here",
        )
    alt, lim = alternative[0].fact, limit[0].fact  # type: ignore[attr-defined]
    hit_points, uses = getattr(alt, "hit_points"), getattr(lim, "uses")  # noqa: B009
    regained = getattr(lim, "regained_on_finishing")  # noqa: B009
    rests = frozenset(str(_value(k)) for k in regained)
    if hit_points < 1 or uses < 1 or not rests:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RELENTLESS_ENDURANCE} is typed in a shape not executed here",
        )
    return Terms(hit_points, uses, rests, certify_template(index, _ORC))


def _blank(maximum: int) -> UsageCounter:
    return UsageCounter(
        counter_id=RELENTLESS_ENDURANCE,
        source=GrantSource(record_key=_ORC, component_key=_COMPONENT),
        maximum=maximum,
        expended=0,
    )


def _counter(state: Dnd5eCharacterState, found: Terms) -> UsageCounter:
    """The trait's counter, or a blank one before its first use (it was
    refused until C24). One stored in another shape refuses."""
    stored = [
        c for c in state.usage_counters or () if c.counter_id == RELENTLESS_ENDURANCE
    ]
    if not stored:
        return _blank(found.uses)
    if stored[0].model_copy(update={"expended": 0}) != _blank(found.uses):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored counter {RELENTLESS_ENDURANCE!r} is not one this runtime "
            "records",
        )
    return stored[0]


def _available(target: TurnSubject) -> tuple[Terms, UsageCounter] | None:
    """The typed terms and unspent counter, or ``None`` (spent)."""
    assert isinstance(target, TurnCharacter) and target.index is not None  # noqa: S101
    found = terms(target.index)
    assert found is not None  # noqa: S101 - callers checked it is typed
    counter = _counter(target.stored.state, found)
    return (found, counter) if counter.expended < found.uses else None


def _typed(target: TurnSubject) -> bool:
    return target.index is not None and terms(target.index) is not None


def _companion(target: TurnSubject) -> bool:
    """A classed companion the GameMaster runs (#231 M2, OD-M2-1): its use is
    the GameMaster's to choose (a monster-treated one never :func:`holds`)."""
    return getattr(target, "zero_hit_point_treatment", None) is not None


def gm_asks(target: TurnSubject) -> bool:
    """Whether a drop of *target* to 0 can ask the GameMaster its use (K-06,
    A-41): an Orc companion, where the Turn can ask a post-roll decision. An
    unregistered sheet never is one, so its pre-die hold stands."""
    from afterworlds.pipeline.rpg import steps

    return holds(target) and _companion(target) and steps.can_decide()


def _offered(target: TurnSubject, offered: bool) -> bool:
    """A route's offer, less a companion's where the GameMaster can't be
    asked (its resolution would reach ``decide_gm`` after the dice)."""
    return offered and (not _companion(target) or gm_asks(target))


def judged_on_hit_points(target: TurnSubject, offered: bool) -> bool:
    """Whether damage to *target*, above 0 Hit Points, is judged on its Hit
    Points before any die: an Orc whose trait is untyped, or typed with a use
    left on a route that cannot offer it (*offered*: the route asks the
    damaged character's own player). Typed and spent, or offered, nothing
    turns on the Hit Points."""
    if not holds(target):
        return False
    hp = target.stored.state.hit_points
    if hp is not None and hp.current <= 0:
        return False
    if not _typed(target):
        return True
    return not _offered(target, offered) and _available(target) is not None


def unanswered(target: TurnSubject, offered: bool) -> bool:
    """Whether a drop to 0 of *target* would skip the trait: the backstop
    the damage seam refuses (untyped, or a use left on a route that does not
    offer it)."""
    return holds(target) and (
        not _typed(target) or (not offered and _available(target) is not None)
    )


def before_damage(target: TurnCharacter, most: int | None, offered: bool) -> None:
    """Before any die of damage to *target*: everything the trait's offer
    reads, and the refusal where it cannot be offered and the damage (its
    *most*, less Temporary Hit Points) could drop the Orc to 0."""
    if not holds(target):
        return
    hp = target.stored.state.hit_points
    assert hp is not None  # noqa: S101 - the damage preflight checked
    if hp.current <= 0:
        return
    offered = _offered(target, offered)
    if _typed(target):
        if _available(target) is None:
            return  # spent: a drop to 0 is an ordinary one
        if offered:
            if target.stored.state.usage_counters is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"the character records no usage counters, where a use of "
                    f"{RELENTLESS_ENDURANCE} is recorded",
                )
            return
    if most is None or most - (hp.temporary or 0) >= hp.current:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's species trait {RELENTLESS_ENDURANCE} can answer "
            "this damage's drop to 0 Hit Points and is not executable here",
        )
    judged = _JUDGED.get()
    if judged is not None:
        key = str(target.subject_id)
        judged[key] = max(judged.get(key, 0), most)


#: The bound each damage preflight judged an Orc's drop on, by subject id,
#: while a Turn collects them (:func:`judging`, #231 M1).
_JUDGED: ContextVar[dict[str, int] | None] = ContextVar("orc_judged", default=None)


@contextmanager
def judging() -> Iterator[dict[str, int]]:
    """Collect, by subject id, the most damage each Orc's drop was judged on
    by the preflights run inside: a Turn sums them so a later operation is
    judged on what the earlier ones can leave."""
    found: dict[str, int] = {}
    token = _JUDGED.set(found)
    try:
        yield found
    finally:
        _JUDGED.reset(token)


def asks(target: TurnSubject, hidden: bool) -> bool:
    """Whether damage to *target* (the acting character) could stop for the
    player's own choice after its dice: a shown drop, typed, a use left."""
    return (
        not hidden
        and holds(target)
        and _typed(target)
        and _available(target) is not None
    )


def _hidden(dice: object) -> bool:
    """Whether the operation resolving on *dice* is hidden from the player
    (``SequenceDice.operation_hidden``); a direct call is shown."""
    return bool(getattr(dice, "operation_hidden", False))


def _hidden_choice(character: TurnCharacter) -> str | None:
    """The standing preference's answer to a hidden drop: use the trait, or
    (absent) save it for later. The single place an Owner change of policy
    for hidden drops would land."""
    preference = character.stored.state.relentless_endurance_hidden_drop
    return USE if preference == _USE_ON_HIDDEN else None


def relentless_endurance(
    character: TurnCharacter, effects: tuple[SheetEffect, ...], dice: object
) -> tuple[tuple[SheetEffect, ...], dict[str, object]] | None:
    """After damage reduces *character* (as it stood before that damage) to
    0 Hit Points without killing it outright: ``None`` unless it is an Orc
    with the trait typed; otherwise the damage's *effects* as the choice
    leaves them, and the record. Spent, the drop stands. Without a decision
    source nothing is chosen for the player and the drop stands."""
    if not holds(character) or not _typed(character):
        return None
    assert character.index is not None  # noqa: S101 - _typed read it
    found = terms(character.index)
    assert found is not None  # noqa: S101
    counter = _counter(character.stored.state, found)
    record: dict[str, object] = {
        "feature": RELENTLESS_ENDURANCE,
        "uses_before": counter.expended,
        "authorities": {f"species:{_ORC}": found.authority},
    }
    if counter.expended >= found.uses:
        record["result"] = "spent"
        return effects, record
    companion = _companion(character)
    if companion:
        record["chooser"] = "gamemaster"
    # A companion holds no standing preference: the GameMaster decides its
    # use, hidden or not (K-06, as Rage's regain); the prompt names no die.
    if _hidden(dice) and not companion:
        record["chosen_by"] = "standing_preference"
        chosen = _hidden_choice(character)
        if chosen is None:
            record["result"] = "saved_for_later"
            return effects, record
    else:
        chosen = decide(
            dice,
            DecisionRequest(
                decider=("character", str(character.subject_id)),
                prompt=(
                    "You are reduced to 0 Hit Points. Drop to "
                    f"{found.hit_points} Hit Point instead (Relentless Endurance)? "
                    "You can't do so again until you finish a Long Rest."
                ),
                options=(
                    DecisionOption(USE, f"Drop to {found.hit_points} Hit Point", ()),
                    DecisionOption(DROP, "No, drop to 0 Hit Points", ()),
                ),
                source_refs=(RELENTLESS_ENDURANCE,),
            ),
        )
    if chosen is None or chosen == DROP:
        record["result"] = "not_asked" if chosen is None else "declined"
        return effects, record
    if chosen != USE:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{chosen!r} is not a Relentless Endurance option",
        )
    kept = tuple(
        e
        for e in effects
        if e.target not in _DROP
        and not (e.target == "rage" and e.operation == "end_effect")
    )
    subject = {"subject_kind": "character", "subject_id": character.subject_id}
    hit_points = SheetEffect(
        target="current_hp",
        operation="set",
        value_json=json.dumps(found.hit_points),
        **subject,  # type: ignore[arg-type]
    )
    used = SheetEffect(
        target="usage_counter",
        operation="set",
        value_json=counter.model_copy(
            update={"expended": counter.expended + 1}
        ).model_dump_json(),
        **subject,  # type: ignore[arg-type]
    )
    record |= {
        "result": "used",
        "hit_points": found.hit_points,
        "uses_after": counter.expended + 1,
    }
    return (*kept, hit_points, used), record


def rest_reset(
    index: AuthorityIndex, counter: UsageCounter, kind: RestKind
) -> tuple[UsageCounter | None, dict[str, str]] | None:
    """What finishing *kind* does to the trait's counter: restored on a typed
    rest, kept otherwise. ``None`` for another counter, or when the trait is
    untyped (then the rest refuses the expended use as untyped)."""
    if counter.counter_id != RELENTLESS_ENDURANCE:
        return None
    found = terms(index)
    if found is None:
        return None
    restored = kind.value in found.regained_on
    after = counter.model_copy(update={"expended": 0}) if restored else None
    return after, {f"species:{_ORC}": found.authority}
