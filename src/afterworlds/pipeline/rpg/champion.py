"""The Champion's turn-start features (CRD Issue 15d, #231 M1, candidate C24).

* Heroic Warrior (``classes.md``:4807, Fighter 10): *"During combat, you can
  give yourself Heroic Inspiration whenever you start your turn without it."*
  It is the player's to take or decline: asked on a shown ``begin_turn`` of a
  character in the tracked encounter that lacks Heroic Inspiration. A hidden
  edge never asks, since asking would reveal it: the standing preference set
  at gain decides (``heroic_warrior_hidden_turn``; absent, the free
  Inspiration is taken; #231 Owner guidance). With no decision source on a
  shown edge nothing is taken.
* Heroic Rally (:4819, Fighter 18): *"At the start of each of your turns, you
  regain Hit Points equal to 5 plus your Constitution modifier if you are
  Bloodied and have at least 1 Hit Point."* Not optional.

Their schema-36 facts are read by family value, as :mod:`.rerolls` reads
C23's: on a release that does not type them (recorded C23) each keeps its
refusal before any die, and a typed fact an override touched refuses. Every
refusal is a preflight hook's (:func:`refuse_untyped_rally`,
:func:`preflight`), which the adapter runs at the preflight and again as the
edge resolves; :func:`begin` executes only typed facts.
"""

from __future__ import annotations

import json

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg import damage, mastery, open_maximum
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.pipeline.rpg.grants import refuse_unchosen_subclass
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = [
    "HEROIC_RALLY",
    "HEROIC_WARRIOR",
    "begin",
    "certain",
    "preflight",
    "refuse_untyped_rally",
]

HEROIC_WARRIOR = "classes.fighter.champion.heroic_warrior"
#: Survivor, whose second benefit is Heroic Rally.
HEROIC_RALLY = "classes.fighter.champion.survivor"
_WARRIOR = (HEROIC_WARRIOR, "heroic_warrior")
_RALLY = (HEROIC_RALLY, "heroic_rally")
GAIN, DECLINE = "heroic_warrior", "decline"


def _value(v: object) -> object:
    return getattr(v, "value", v)


def _held(character: TurnCharacter, feature: str) -> bool:
    """Whether the character has gained subclass *feature*, by the gain level
    its own record types; untyped, it cannot be executed and refuses. The
    subclass must be its class's under the effective authority: a recorded
    one that is not (a legacy sheet) refuses until the sheet is repaired."""
    assert character.index is not None  # noqa: S101 - callers checked
    for cl in character.stored.state.classes or ():
        sub = cl.subclass_record_key
        if not sub or not feature.startswith(sub + "."):
            continue
        if not character.index.is_member(cl.class_record_key, sub):
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"{sub} is not a subclass of {cl.class_record_key} under this "
                "Rules Package; repair the sheet before using its features",
            )
        levels = [
            e.level
            for e in character.index.progression(feature)
            if e.entitlement_key == feature
        ]
        if not levels:
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY, f"{feature} types no gain level"
            )
        if min(levels) <= cl.level:
            return True
    return False


def _unchosen(character: TurnCharacter, feature: str) -> None:
    assert character.index is not None  # noqa: S101 - callers checked
    refuse_unchosen_subclass(character.index, character.stored.state, feature.__eq__)


def _fact(character: TurnCharacter, part: tuple[str, str], family: str) -> object:
    """The one fact of *family* on *part*, or ``None`` when untyped."""
    index = character.index
    assert index is not None  # noqa: S101 - callers checked
    component = index.component(*part)
    found = [
        ef
        for ef in (component.facts if component else ())
        if _value(getattr(ef.fact, "FAMILY", None)) == family
    ]
    if not found:
        return None
    assert component is not None  # noqa: S101 - facts found on it
    if len(found) != 1 or found[0].qualifier is not None or component.applies_when:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{part[0]}/{part[1]} is typed in a shape this turn start does not "
            "execute",
        )
    certify_template(index, part[0])  # an override of the feature refuses
    return found[0].fact


def _rally(
    character: object, refuse: bool = False
) -> tuple[SheetEffect, dict[str, object]] | None:
    """Heroic Rally's regain as the turn begins, with its record, or ``None``
    when it does not apply or is untyped (then, with *refuse*, an applicable
    one refuses)."""
    if not isinstance(character, TurnCharacter) or character.index is None:
        return None
    state = character.stored.state
    hp = state.hit_points
    if hp is not None and hp.current >= 1 and damage.bloodied(character):
        # An unchosen subclass could hold it (#231 AC2).
        _unchosen(character, HEROIC_RALLY)
    if hp is None or not _held(character, HEROIC_RALLY):
        return None
    fact = _fact(character, _RALLY, "turn_start_hit_point_regain")
    if fact is None:
        if refuse and hp.current >= 1 and damage.bloodied(character):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{HEROIC_RALLY}/heroic_rally heals the Bloodied character as "
                "its turn begins and is not executable here",
            )
        return None
    minimum = getattr(fact, "minimum_hit_points")  # noqa: B009
    bloodied = getattr(fact, "while_bloodied")  # noqa: B009
    if bloodied and hp.current >= minimum:
        open_maximum.refuse_bloodied_read(character)  # #231 M1 AC2
    if hp.current < minimum or (bloodied and not damage.bloodied(character)):
        return None
    ability = AbilityScore(str(_value(getattr(fact, "adds_modifier"))))  # noqa: B009
    score, _ = ability_score(character.index, state, ability)
    amount = max(0, getattr(fact, "base") + (score - 10) // 2)  # noqa: B009
    # The reduced maximum, as damage.bloodied and damage.regenerate read it.
    # No cap guard: it adds Constitution (classes.md:4819), whose read refuses.
    after = min(hp.maximum - (hp.maximum_reduction or 0), hp.current + amount)
    effect = SheetEffect(
        target="current_hp",
        operation="set",
        value_json=json.dumps(after),
        subject_kind="character",
        subject_id=character.subject_id,
    )
    return effect, {
        "feature": f"{HEROIC_RALLY}/heroic_rally",
        "before": hp.current,
        "after": after,
        "authority": certify_template(character.index, HEROIC_RALLY),
    }


def _in_combat(character: TurnCharacter, coordination: TurnCoordination | None) -> bool:
    encounter = coordination.encounter if coordination is not None else None
    return encounter is not None and mastery.reference(character) in {
        e.subject for e in encounter.order
    }


def _warrior(
    character: object, coordination: TurnCoordination | None, refuse: bool = False
) -> dict[str, object] | None:
    """Heroic Warrior's offer as the turn begins, or ``None`` when it has
    none to make or is untyped (then, with *refuse*, an applicable one
    refuses)."""
    if not isinstance(character, TurnCharacter) or character.index is None:
        return None
    # ``None`` is an unready sheet, refused before play; ``True`` holds one.
    if character.stored.state.heroic_inspiration is not False:
        return None
    if _in_combat(character, coordination):
        # An unchosen subclass could hold it (#231 AC2).
        _unchosen(character, HEROIC_WARRIOR)
    if not _held(character, HEROIC_WARRIOR):
        return None
    fact = _fact(character, _WARRIOR, "heroic_inspiration_turn_gain")
    combat = _in_combat(character, coordination)
    if fact is None:
        if refuse and combat:
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{HEROIC_WARRIOR}/heroic_warrior gives the character Heroic "
                "Inspiration as its turn begins in combat and is not "
                "executable here",
            )
        return None
    if getattr(fact, "during_combat") and not combat:  # noqa: B009
        return None
    return {
        "feature": f"{HEROIC_WARRIOR}/heroic_warrior",
        "authority": certify_template(character.index, HEROIC_WARRIOR),
    }


def _standing_gain(character: TurnCharacter) -> bool:
    """A hidden edge's answer: the standing preference, absent = gain."""
    return character.stored.state.heroic_warrior_hidden_turn != DECLINE


def _inspired(character: TurnCharacter) -> SheetEffect:
    return SheetEffect(
        target="heroic_inspiration",
        operation="set",
        value_json="true",
        subject_kind="character",
        subject_id=character.subject_id,
    )


def refuse_untyped_rally(subject: object) -> None:
    """Refuse, before any die, a turn start an untyped Heroic Rally would heal
    (the hook the AC1 comparison's negative control bypasses)."""
    _rally(subject, refuse=True)


def preflight(
    subject: object, coordination: TurnCoordination | None, hidden: bool
) -> None:
    """Refuse, before any die, a turn start Heroic Warrior would change and
    this adapter cannot execute: untyped. *hidden* is kept for the hook's
    callers; a hidden edge is decided by the standing preference."""
    del hidden
    _warrior(subject, coordination, refuse=True)


def certain(
    subject: object,
    coordination: TurnCoordination | None = None,
    hidden: bool = False,
) -> tuple[SheetEffect, ...]:
    """The turn start's effects whatever any decision gives: Heroic Rally's,
    and on a hidden edge Heroic Warrior's standing choice to gain."""
    rally = _rally(subject)
    effects: tuple[SheetEffect, ...] = () if rally is None else (rally[0],)
    if hidden and _warrior(subject, coordination) is not None:
        assert isinstance(subject, TurnCharacter)  # noqa: S101 - _warrior checked
        if _standing_gain(subject):
            effects = (*effects, _inspired(subject))
    return effects


def begin(
    subject: object,
    coordination: TurnCoordination | None,
    dice: object,
    hidden: bool = False,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """The turn start's effects and their record: Heroic Rally's regain, then
    Heroic Warrior's offer (taken, declined or not asked; on a hidden edge
    never asked, the standing preference deciding). The preflight hooks ran
    first, on this same reading."""
    effects: list[SheetEffect] = []
    record: dict[str, object] = {}
    rally = _rally(subject)
    if rally is not None:
        effects.append(rally[0])
        record["heroic_rally"] = rally[1]
    offer = _warrior(subject, coordination)
    if offer is None:
        return tuple(effects), record
    assert isinstance(subject, TurnCharacter)  # noqa: S101 - _warrior checked
    inspired = _inspired(subject)
    if hidden:
        gain = _standing_gain(subject)
        if gain:
            effects.append(inspired)
        record["heroic_warrior"] = {
            **offer,
            "result": "gained" if gain else "declined",
            "chosen_by": "standing_preference",
        }
        return tuple(effects), record
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(subject.subject_id)),
            prompt=(
                "Your turn begins without Heroic Inspiration. Give yourself "
                "Heroic Inspiration (Heroic Warrior)?"
            ),
            options=(
                DecisionOption(GAIN, "Gain Heroic Inspiration", (inspired,)),
                DecisionOption(DECLINE, "No, start the turn without it", ()),
            ),
            source_refs=(f"{HEROIC_WARRIOR}/heroic_warrior",),
        ),
    )
    if chosen == GAIN:
        effects.append(inspired)
    result = {GAIN: "gained", DECLINE: "declined", None: "not_asked"}.get(chosen)
    if result is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, f"{chosen!r} is not a Heroic Warrior option"
        )
    record["heroic_warrior"] = {**offer, "result": result}
    return tuple(effects), record
