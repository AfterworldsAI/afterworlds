"""The GameMaster's award of Heroic Inspiration (CRD Issue 15d, #231 M1).

``playing-the-game.md``:417-425: "Your GM can give you Heroic Inspiration
for a variety of reasons", and "You can never have more than one instance of
Heroic Inspiration. If something gives you Heroic Inspiration and you already
have it, you can give it to a player character in your group who lacks it."
(``rules-glossary.md``:869: otherwise "it's lost".)

*When* is the GameMaster's latitude: code sets no threshold. Code owns who
receives it (the story's one character: the proposal names no one), what
follows (gained, or a duplicate lost), and that the binding types the award
and the limit. The award comes **after** the Turn's operations: everything
that could refuse it is checked before any die (:func:`check`); its outcome
is settled on the holding those operations left (:func:`record`), so it is
never spent on the Turn's own rolls. Untyped, it refuses by name before
anything is written. The award is a code-built record with no die,
delivered, audited and rolled back with its Turn (``rpg_roll_audit``).

A Turn that pauses for the Sojourner keeps the award pending, its reason on
the sequence's backend plan only; the sequence's final delivery gives it
after the last operation, checked again (:func:`given`), exactly once with
that delivery (ADR-015b). A fall joined after the Turn's operations moves it
after the fall.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable
from typing import TYPE_CHECKING

from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    ResolvedAdjudicationRecord,
    SheetEffect,
    WriterAdjudicationView,
)
from afterworlds.pipeline.rpg import rerolls
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_award,
)

if TYPE_CHECKING:
    from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = [
    "AWARD",
    "AWARD_REF",
    "LABEL",
    "LIMIT_REF",
    "Checked",
    "check",
    "given",
    "held_after",
    "reason_of",
    "record",
    "writer_view",
]

#: The provenance's operation: a code-owned record, not a manifest operation.
#: ``services.rpg_sheet`` finds a delivered award by it and by :data:`LABEL`.
AWARD = "heroic_inspiration_award"
LABEL = "Heroic Inspiration"
_RECORD = "play.d20_tests"
_GAINING = (_RECORD, "gaining_heroic_inspiration")
_LIMIT = (_RECORD, "only_one_heroic_inspiration")
AWARD_REF = "/".join(_GAINING)
LIMIT_REF = "/".join(_LIMIT)
#: C25's family (schema 37), matched by value as ``rerolls`` matches its own:
#: no field, the family is the whole claim.
_FAMILY = "heroic_inspiration_award"


@dataclasses.dataclass(frozen=True)
class Checked:
    """What an award rests on, settled before any die."""

    authorities: dict[str, str]
    certification: dict[str, str]


def _facts(component: object, family: str) -> list[object]:
    return [
        ef.fact
        for ef in getattr(component, "facts", ())
        if rerolls._family(ef.fact) == family
    ]


def _fieldless(fact: object) -> bool:
    return dataclasses.is_dataclass(fact) and not dataclasses.fields(fact)


def check(character: TurnCharacter) -> Checked:
    """Everything that could refuse an award to *character*, before any die:
    another release, an override on either rule or their record, the award
    or the limit untyped or in a shape not executed, or a sheet recording no
    holding."""
    index = character.index
    if index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    # The pinned pair (another release, an absent or overridden rule).
    certification = certify_award(index)
    gaining = index.component(*_GAINING)
    limit = index.component(*_LIMIT)
    assert gaining is not None and limit is not None  # noqa: S101 - certified
    # The record-level override policy every Heroic Inspiration reader shares
    # (an override elsewhere in the record, authentic S1 apart).
    authorities = {
        f"source:{ref}": rerolls._certified(index, *key, component)
        for ref, key, component in (
            (AWARD_REF, _GAINING, gaining),
            (LIMIT_REF, _LIMIT, limit),
        )
    }
    awards = _facts(gaining, _FAMILY)
    if not awards:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            f"{AWARD_REF} is prose under this binding: the GameMaster's Heroic "
            "Inspiration award is not typed, so it is not executed",
        )
    if (
        len(awards) != 1
        or not _fieldless(awards[0])
        or gaining.applies_when is not None
        or any(ef.qualifier is not None for ef in gaining.facts)
    ):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{AWARD_REF} is typed in a shape this award does not execute",
        )
    limits = _facts(limit, "heroic_inspiration_limit")
    if len(limits) != 1 or getattr(limits[0], "at_most", None) != 1:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            f"{LIMIT_REF} must type a limit of one before an award executes",
        )
    if character.stored.state.heroic_inspiration is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE,
            "the character's sheet records no Heroic Inspiration holding",
        )
    return Checked(authorities=authorities, certification=certification)


def held_after(
    character: TurnCharacter, records: Iterable[ResolvedAdjudicationRecord]
) -> bool:
    """The character's holding once *records* (the Turn's operations, in
    order) are applied: a reroll's spend, Heroic Warrior's or a rest's gain."""
    held = character.stored.state.heroic_inspiration is True
    for rec in records:
        for effect in rec.sheet_effects:
            if (
                effect.target == "heroic_inspiration"
                and effect.operation == "set"
                and effect.subject_kind in (None, "character")
                and effect.subject_id in (None, character.subject_id)
            ):
                held = json.loads(effect.value_json) is True
    return held


def record(
    character: TurnCharacter,
    reason: str,
    checked: Checked,
    *,
    held: bool,
    gm_cheating: bool,
) -> ResolvedAdjudicationRecord:
    """The award, last in its Turn, to a character holding *held* after the
    Turn's operations: gained, or a duplicate lost.

    shortcut: the group is the story's one player character (ADR-015c), so a
    duplicate is lost unasked; a multi-character group would offer it to one
    who lacks it."""
    effects = (
        ()
        if held
        else (
            SheetEffect(
                target="heroic_inspiration",
                operation="set",
                value_json="true",
                subject_kind="character",
                subject_id=character.subject_id,
            ),
        )
    )
    b = character.index.binding if character.index is not None else None
    provenance = {
        "operation": AWARD,
        "by": "gamemaster",
        "outcome": "lost" if held else "gained",
        "before": held,
        "after": True,
        # GameMaster-only: kept on the backend audit row, never shown.
        "reason": reason,
        "authorities": checked.authorities,
        "certification": checked.certification,
        "binding": (
            None
            if b is None
            else {
                "package_uuid": str(b.package_uuid),
                "release_version": b.release_version,
                "projection_uuid": str(b.mechanical_projection_uuid),
                "override_set_uuid": str(b.override_set_uuid),
            }
        ),
    }
    return ResolvedAdjudicationRecord(
        check_label=LABEL,
        visibility=RollVisibility.SHOWN,
        expression="",
        raw_rolls=(),
        modifiers_json=json.dumps(provenance, sort_keys=True),
        total=0,
        outcome="undetermined",
        sheet_effects=effects,
        source="ai",
        gm_cheating_at_roll=gm_cheating,
    )


def reason_of(award: ResolvedAdjudicationRecord) -> str:
    """The GameMaster's reason on *award* (backend only)."""
    return str(json.loads(award.modifiers_json)["reason"])


def given(
    character: TurnCharacter,
    reason: str,
    records: Iterable[ResolvedAdjudicationRecord],
    *,
    gm_cheating: bool,
    beside: Iterable[ResolvedAdjudicationRecord],
    hidden: bool = False,
) -> tuple[ResolvedAdjudicationRecord, WriterAdjudicationView]:
    """A pending award given after *records* (the operations not yet applied
    to *character*), checked again first: a paused Turn's final delivery, or
    a Turn a fall joined after it. Its view is told apart only when nothing
    *beside* it is hidden, nor any roll of its Turn they omit (*hidden*)."""
    award = record(
        character,
        reason,
        check(character),
        held=held_after(character, records),
        gm_cheating=gm_cheating,
    )
    hidden = hidden or any(r.visibility is RollVisibility.HIDDEN for r in beside)
    return award, writer_view(award, beside_hidden=hidden)


def writer_view(
    record: ResolvedAdjudicationRecord, *, beside_hidden: bool = False
) -> WriterAdjudicationView:
    """Code's words only: never the GameMaster's reason. Beside a hidden
    roll the outcome is not told apart, since a hidden reroll's spend could
    be what made the award count."""
    lost = json.loads(record.modifiers_json)["outcome"] == "lost"
    if beside_hidden:
        summary = (
            "The GameMaster gives the character Heroic Inspiration; a character "
            "holds at most one."
        )
    elif lost:
        summary = (
            "The GameMaster gives the character Heroic Inspiration, but the "
            "character already has it and can hold only one, so this one is lost."
        )
    else:
        summary = "The GameMaster gives the character Heroic Inspiration."
    return WriterAdjudicationView(
        check_label=LABEL,
        visibility=RollVisibility.SHOWN,
        player_facing_summary=summary,
    )
