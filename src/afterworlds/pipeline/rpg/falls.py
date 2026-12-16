"""A fall's damage and Prone, recorded by Sojourn (issue #211, ADR-015).

Movement adjudication rolls a fall on the dice rails (``movement._fall``) and
the mapper only saves where the mover ended. What the fall does to the mover
is Sojourn's: this module turns the rolled fall into one resolved record,
whose audit row and sheet effects the Turn writes atomically with the
delivered Turn, like any other roll (Fork B1). It reads the rules through the
mover's authority (``damage.take_damage``) and writes nothing itself.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import (
    ApplicabilityKind,
    ConditionKind,
    DamageOutcome,
    DamageType,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    ResolvedAdjudicationRecord,
    SheetEffect,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.damage import take_damage, with_relentless_rage
from afterworlds.pipeline.rpg.defense import (
    _held_features,
    active_items,
    condition_immune,
    template_digests,
)
from afterworlds.pipeline.rpg.dice import request
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.movement import FallRoll, fall_request
from afterworlds.services.dnd5e_state.turn import TurnCharacter

if TYPE_CHECKING:
    from afterworlds.pipeline.rpg.steps import SequenceDice

#: Damage outcomes after which nothing lands Prone.
_DEAD = frozenset({"died", "died_massive_damage", "died_by_attack", "already_dead"})

#: The sheet fields a fall's damage sets; another record of the same Turn
#: setting one would be overwritten, so the Turn refuses that pairing.
HIT_POINT_TARGETS = frozenset({"current_hp", "temporary_hp", "death_state"})


def fall_operation(
    fall: FallRoll,
    mover: TurnCharacter,
    dice: SequenceDice,
    *,
    gm_cheating: bool,
) -> tuple[ResolvedAdjudicationRecord, WriterAdjudicationView]:
    """The fall as one operation of an action-resolution sequence (CRD Issue
    15d): its die on the sequence's ledger, then :func:`fall_record` with
    the sequence as decision source, so Relentless Rage's question pauses
    durably. *fall* gives the depth, expression and Prone; its die is the
    one *dice* serves (the move's own roll, accepted when the sequence
    began, then from the ledger), never rolled again."""
    if not fall.expression:  # too short to roll: no die, no damage
        return fall_record(fall, mover, gm_cheating=gm_cheating, dice=dice)
    result = request(dice, fall.expression, fall_request(fall.depth_ft, dice.actor))
    rolled = replace(fall, raw_rolls=tuple(result.raw_rolls), total=result.chosen)
    return fall_record(rolled, mover, gm_cheating=gm_cheating, dice=dice)


#: What changes a fall's damage beyond the mover's damage responses (CRD
#: Issue 15d AC1, #231 M1): the Monk's Slow Fall Reaction (``classes.md``:5117)
#: and a worn Ring of Feather Falling (``magic-items.md``:3568). Neither is
#: typed, so a fall onto a holder refuses before any effect.
FALL_FEATURES = frozenset({"classes.monk.slow_fall"})
FALL_ITEMS = frozenset({"magic_items.ring_of_feather_falling"})


def refuse_fall_contributors(mover: TurnCharacter) -> None:
    """Refuse a fall whose damage a held feature or worn item could change."""
    index = mover.index
    if index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY, "the mover's authority is not resolved"
        )
    held = sorted(_held_features(mover, index) & FALL_FEATURES)
    worn = active_items(mover, FALL_ITEMS)  # the Ring requires attunement (:3566)
    if held or worn:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the mover's {(held + worn)[0]} can change a fall's damage and is not "
            "executable here",
        )


def relentless_asked(fall: FallRoll, mover: TurnCharacter) -> bool:
    """Whether *fall* would offer *mover* Relentless Rage's save: it is
    raging with the feature and the fall's damage drops it to 0 without
    killing it (:func:`.damage.with_relentless_rage`)."""
    from afterworlds.pipeline.rpg import rage

    return (
        fall.total > 0
        and rage.relentless_holder(mover)
        and take_damage(
            mover, fall.total, DamageType.BLUDGEONING, critical=False, relentless=True
        ).outcome
        == "unconscious_and_dying"
    )


def fall_record(
    fall: FallRoll,
    mover: TurnCharacter,
    *,
    gm_cheating: bool,
    dice: SequenceDice | None = None,
) -> tuple[ResolvedAdjudicationRecord, WriterAdjudicationView]:
    """The fall's record and Writer view for *mover*, or a typed refusal
    (``AdjudicationRefusal``) when its authority can't settle the damage.
    *dice*: a sequence's decision source, which offers Relentless Rage's
    save at a drop to 0 (:func:`.damage.with_relentless_rage`); without
    one, that drop refuses (the save is never silently skipped)."""
    if fall.expression:  # a fall too short to roll has no damage to change
        refuse_fall_contributors(mover)
    effects: list[SheetEffect] = []
    damage: dict[str, object] | None = None
    outcome = "none"
    taken = 0
    # A raging mover's Resistance rests on Rage (none certified otherwise).
    templates = template_digests(mover)
    # Prone's authority is read before any damage or decision: a fall that
    # cannot settle Prone refuses before Relentless Rage is ever asked.
    immune: bool | AdjudicationRefusal = False
    if fall.prone:
        if not _prone_needs_damage(mover):
            raise AdjudicationRefusal(
                RefusalKind.MISSING_AUTHORITY,
                "glossary.falling › prone_on_landing: not Prone on any damage",
            )
        try:
            immune = condition_immune(mover, ConditionKind.PRONE)
        except AdjudicationRefusal as exc:
            immune = exc  # refuses only where Prone turns out to be needed
    if fall.total > 0:
        result = take_damage(
            mover,
            fall.total,
            DamageType.BLUDGEONING,
            critical=False,
            relentless=dice is not None,
        )
        # Whether Prone is needed rests on the damage taken and on death
        # alone, which neither Relentless answer changes: settled here,
        # before the question.
        if (
            isinstance(immune, AdjudicationRefusal)
            and result.taken > 0
            and result.outcome not in _DEAD
        ):
            raise immune
        if dice is not None:
            result = with_relentless_rage(mover, result, dice)
        effects.extend(result.effects)
        damage = result.provenance()
        outcome = result.outcome
        taken = result.taken
    prone = "not_applicable"
    if fall.prone:
        if taken == 0:
            # "lands Prone unless it avoids taking any damage from the fall"
            prone = "no_damage"
        elif outcome in _DEAD:
            prone = "dead"
        elif immune:
            prone = "immune"
        elif any(
            c.condition is ConditionKind.PRONE
            for c in mover.stored.state.conditions or ()
        ):
            prone = "already_prone"
        else:
            prone = "applied"
            effects.append(
                SheetEffect(
                    target="prone",
                    operation="apply_condition",
                    value_json=json.dumps(
                        {
                            "instance_id": new_id(),
                            "condition": ConditionKind.PRONE.value,
                            "visibility": ConditionVisibility.VISIBLE.value,
                            "source": {
                                "record_key": "glossary.falling",
                                "component_key": "prone_on_landing",
                            },
                        }
                    ),
                    subject_kind="character",
                    subject_id=mover.sheet_id,
                )
            )
    label = f"Falling {fall.depth_ft} ft"
    record = ResolvedAdjudicationRecord(
        check_label=label,
        visibility=RollVisibility.SHOWN,
        expression=fall.expression,
        raw_rolls=fall.raw_rolls,
        modifiers_json=json.dumps(
            {
                "operation": "fall",
                "depth_ft": fall.depth_ft,
                "damage_type": DamageType.BLUDGEONING.value,
                "damage": damage,
                "prone": prone,
                "source_refs": ["glossary.falling"],
                **({"templates": templates} if templates else {}),
            },
            sort_keys=True,
        ),
        total=fall.total,
        outcome="undetermined",
        sheet_effects=tuple(effects),
        source="ai",
        gm_cheating_at_roll=gm_cheating,
    )
    return record, writer_view(record)


def fall_stored(fall: FallRoll) -> dict[str, object]:
    """What a sequence keeps of *fall*: never its die (that is a ledger step)."""
    return {
        "depth_ft": fall.depth_ft,
        "expression": fall.expression,
        "prone": fall.prone,
    }


def fall_from(stored: dict[str, object]) -> FallRoll:
    return FallRoll(
        depth_ft=int(stored["depth_ft"]),  # type: ignore[call-overload]
        expression=str(stored["expression"]),
        raw_rolls=(),
        total=0,
        prone=bool(stored["prone"]),
    )


def is_fall(record: ResolvedAdjudicationRecord) -> bool:
    """Whether *record* is a fall's: any other record's provenance, however
    shaped, is simply not one."""
    try:
        facts = json.loads(record.modifiers_json)
    except ValueError:
        return False
    return isinstance(facts, dict) and facts.get("operation") == "fall"


def writer_view(record: ResolvedAdjudicationRecord) -> WriterAdjudicationView:
    """A fall record's Writer view, from the record alone (a sequence's
    delivery rebuilds it from its ledger)."""
    facts = json.loads(record.modifiers_json)
    damage = facts["damage"]
    return WriterAdjudicationView(
        check_label=record.check_label,
        visibility=RollVisibility.SHOWN,
        player_facing_summary=_summary(
            facts["depth_ft"],
            damage,
            "none" if damage is None else damage["outcome"],
            facts["prone"],
        ),
        total=record.total,
    )


def _prone_needs_damage(mover: TurnCharacter) -> bool:
    """Whether the mover's authority lands it Prone on any damage from the
    fall: ``prone_on_landing`` applies on the ``any_damage`` outcome."""
    index = mover.index
    record = index.record("glossary.falling") if index is not None else None
    if record is None:
        return False
    whens = [
        c.applies_when
        for c in record.components
        if c.semantic_key == "prone_on_landing"
    ]
    return (
        len(whens) == 1
        and whens[0] is not None
        and whens[0].kind is ApplicabilityKind.DAMAGE_OUTCOME
        and whens[0].damage_outcome is DamageOutcome.ANY_DAMAGE
        and not whens[0].negated
    )


def _summary(
    depth_ft: int, damage: dict[str, object] | None, outcome: str, prone: str
) -> str:
    parts = [f"Fell {depth_ft} ft"]
    if damage is not None:
        parts.append(f"took {damage['taken']} bludgeoning damage")
        relentless = damage.get("relentless_rage")
        if isinstance(relentless, dict) and relentless.get("result") == "succeeded":
            parts.append(
                "would have dropped to 0 Hit Points, but Relentless Rage kept them "
                f"standing at {relentless['hit_points']} Hit Points"
            )
        follows = {
            "unconscious_and_dying": "dropped to 0 Hit Points, Unconscious",
            "death_save_failure": "already at 0 Hit Points, failed a death save",
            "died": "died",
            "died_massive_damage": "died",
            "already_dead": "was already dead",
        }.get(outcome)
        if follows is not None:
            parts.append(follows)
    if prone == "applied":
        parts.append("landed Prone")
    return ", ".join(parts) + "."
