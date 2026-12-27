"""The Paladin's auras and Mindless Rage, executed from typed facts — CRD
Issue 15d (#231) M1.

* **Aura of Protection** (``classes.md``:5621): the holder and its allies in
  the aura add the holder's Charisma modifier (minimum +1) to saving throws;
  inactive while the holder is Incapacitated; a creature benefits from only
  one at a time and chooses which (:5627).
* **Aura Expansion** (:5645): the aura becomes a 30-foot Emanation.
* **Aura of Courage** (:5633) and **Aura of Devotion** (:5976): Immunity to
  Frightened, Charmed, for the holder and its allies in its Aura of
  Protection; an ally already so conditioned is unaffected while there.
* **Mindless Rage** (:359): Immunity to Charmed and Frightened while raging;
  entering Rage ends them.

No accepted binding types these yet: C25 proposes them (schema 37,
``.claude-pr/m1-award-scratch/authority.md``), and its classes do not exist
in this tree. They are therefore read **by payload** (:func:`payload`): a
component with none of these facts is *untyped* and every earlier refusal
stands; one carrying exactly the shape below executes; any other shape
refuses by name. Who is covered is the GameMaster's identification
(``auras_in_range``), set on each subject for one operation
(``aura_cover``, :func:`cover`), as a sunlight determination is.

"Immunity to a condition ... doesn't affect you in any way"
(``rules-glossary.md``:909): a covered creature's existing Charmed or
Frightened stays recorded and has no effect while it is covered
(:func:`immune`, read by :func:`.conditions.effective`); it is never cleared
here, so it resumes when the cover ends. Only entering Rage ends one.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import replace
from enum import Enum
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    ProgressionEntryFact,
)
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "COURAGE",
    "DEVOTION",
    "EXPANSION",
    "MINDLESS_RAGE",
    "PROTECTION",
    "cover",
    "coverage",
    "executable",
    "immune",
    "immunities",
    "mindless_entry",
    "payload",
    "reach",
    "save_bonus",
]

PROTECTION = "classes.paladin.aura_of_protection"
EXPANSION = "classes.paladin.aura_expansion"
COURAGE = "classes.paladin.aura_of_courage"
DEVOTION = "classes.paladin.oath_of_devotion.aura_of_devotion"
MINDLESS_RAGE = "classes.barbarian.path_of_the_berserker.mindless_rage"
_RAGE = "classes.barbarian.rage/rage"
_OF_PROTECTION = f"{PROTECTION}/aura_of_protection"

#: The Immunity each aura gives the holder and its covered allies.
IMMUNITY: dict[str, ConditionKind] = {
    COURAGE: ConditionKind.FRIGHTENED,
    DEVOTION: ConditionKind.CHARMED,
}
_MINDLESS = frozenset({ConditionKind.CHARMED, ConditionKind.FRIGHTENED})


def _immunity(condition: str) -> dict[str, object]:
    return {
        "family": "aura_condition_immunity",
        "condition": condition,
        "aura": _OF_PROTECTION,
    }


#: The exact payloads each component executes (C25 as proposed). Its
#: ``progression_entry`` is not part of the shape.
SHAPES: dict[str, tuple[str, list[dict[str, object]]]] = {
    PROTECTION: (
        "aura_of_protection",
        [
            {
                "family": "feature_aura",
                "emanation_ft": 10,
                "inactive_while_holder_has": "incapacitated",
            },
            {"family": "aura_save_bonus", "modifier": "charisma", "minimum": 1},
            {
                "family": "aura_benefit_exclusivity",
                "at_most": 1,
                "beneficiary_chooses": True,
            },
        ],
    ),
    EXPANSION: (
        "aura_expansion",
        [
            {
                "family": "aura_size_replacement",
                "of": _OF_PROTECTION,
                "emanation_ft": 30,
            }
        ],
    ),
    COURAGE: ("aura_of_courage", [_immunity("frightened")]),
    DEVOTION: ("aura_of_devotion", [_immunity("charmed")]),
    MINDLESS_RAGE: (
        "mindless_rage",
        [
            {
                "family": "condition_immunity_while_active",
                "conditions": ["charmed", "frightened"],
                "while_active": _RAGE,
            }
        ],
    ),
}


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = {
            f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)
        }
        # A component reference reads as "record/component" in either form.
        if set(fields) == {"record_key", "component_key"}:
            return f"{fields['record_key']}/{fields['component_key']}"
        return fields
    if isinstance(value, dict):
        if set(value) == {"record_key", "component_key"}:
            return f"{value['record_key']}/{value['component_key']}"
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, frozenset, set)):
        items = [_plain(v) for v in value]
        # Order carries no meaning in these shapes (a set of conditions).
        return sorted(items, key=lambda v: json.dumps(v, sort_keys=True))
    return value


def payload(fact: object) -> dict[str, object]:
    """``{"family": ..., **fields}`` of a typed fact, of any family: the C25
    classes are not importable here, so the shape is compared, not the
    class."""
    family = getattr(getattr(fact, "FAMILY", None), "value", None)
    if family is None or not dataclasses.is_dataclass(fact):
        return {"family": repr(type(fact).__name__)}
    body = _plain(fact)
    assert isinstance(body, dict)  # noqa: S101 - a dataclass instance
    return {"family": family, **body}


def _key(p: dict[str, object]) -> str:
    return json.dumps(p, sort_keys=True)


def typed(index: AuthorityIndex, feature: str) -> bool:
    """Whether *feature*'s component carries its C25 shape exactly: ``False``
    untyped (none of its facts but its progression entry), a refusal for any
    other shape."""
    component_key, wanted = SHAPES[feature]
    component = index.component(feature, component_key)
    facts = [
        f.fact
        for f in (component.facts if component is not None else ())
        if not isinstance(f.fact, ProgressionEntryFact)
    ]
    if not facts:
        return False
    if sorted(_key(payload(f)) for f in facts) != sorted(map(_key, wanted)):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{feature}/{component_key} is typed in a shape this runtime does not "
            "execute",
        )
    return True


def _held(character: TurnCharacter) -> set[str]:
    from afterworlds.pipeline.rpg.saves import _held_keys

    assert character.index is not None  # noqa: S101 - callers read it
    return _held_keys(character, character.index, frozenset(SHAPES))


def _certified(index: AuthorityIndex, feature: str) -> bool:
    """*feature*'s record is the certified authority (the shared subject
    rule, :func:`certify_template`): no override supplied, replaced or
    suppressed any part of it. The release is the operation's to certify
    (``certify``, ``certify_fall``), once, not each reader's."""
    try:
        certify_template(index, feature)
    except AdjudicationRefusal:
        return False
    return True


def executable(character: TurnCharacter) -> frozenset[str]:
    """The features of :data:`SHAPES` *character* holds that execute under
    its binding: each typed and certified (:func:`_certified`), Courage and
    Devotion only with the Aura of Protection they ride on executable, and
    that aura only with Aura Expansion executable once held (its reach). A
    held one typed in another shape refuses; one not executable is left to
    the holds that refuse it wherever it could change an outcome."""
    if character.index is None:
        return frozenset()
    held = _held(character) & SHAPES.keys()
    index = character.index
    # Certified first: an override's shape is not this authority's to refuse.
    out = {k for k in held if _certified(index, k) and typed(index, k)}
    if PROTECTION in out and EXPANSION in held and EXPANSION not in out:
        out.discard(PROTECTION)
    if PROTECTION not in out:
        out -= IMMUNITY.keys()
    out.discard(EXPANSION)
    return frozenset(out)


def reach(character: TurnCharacter) -> int:
    """The holder's Aura of Protection, in feet: 10, or 30 with Aura
    Expansion (typed)."""
    return 30 if EXPANSION in _held(character) else 10


def active(holder: TurnCharacter) -> bool:
    """The holder's auras work: it is not Incapacitated (*"The aura is
    inactive while you have the Incapacitated condition"*)."""
    from afterworlds.pipeline.rpg.conditions import effective

    assert holder.index is not None  # noqa: S101 - callers read it
    return not any(
        e.condition is ConditionKind.INCAPACITATED
        for e in effective(holder, holder.index, raw=True)
    )


def _bonus(holder: TurnCharacter) -> int:
    from afterworlds.pipeline.rpg.open_increases import ability_score

    assert holder.index is not None  # noqa: S101 - callers read it
    score, _ = ability_score(holder.index, holder.stored.state, AbilityScore.CHARISMA)
    return max(1, (score - 10) // 2)


def _covering(subject: TurnSubject) -> list[TurnCharacter]:
    """*subject* itself when it holds an aura, then the holders covering it in
    this operation."""
    own = [subject] if isinstance(subject, TurnCharacter) else []
    return [*own, *subject.aura_cover]


def save_bonus(
    subject: TurnSubject,
) -> tuple[int, str, dict[str, str]] | None:
    """The Aura of Protection bonus to *subject*'s saving throws now: its own,
    or a covering holder's, whichever is highest (one at a time, never
    summed; choosing loses no Immunity, which turns on being in the aura,
    so the highest is no tradeoff). The bonus, its holder and the holder
    feature's certified digest; ``None`` when no working aura covers it."""
    best: tuple[int, TurnCharacter] | None = None
    for holder in _covering(subject):
        if holder.index is None or PROTECTION not in executable(holder):
            continue
        if not active(holder):
            continue
        bonus = _bonus(holder)
        if best is None or bonus > best[0]:
            best = (bonus, holder)
    if best is None:
        return None
    bonus, holder = best
    assert holder.index is not None  # noqa: S101 - checked above
    mine = holder is subject
    where = (
        f"feature:{PROTECTION}"
        if mine
        else f"character:{holder.subject_id}/{PROTECTION}"
    )
    return (
        bonus,
        str(holder.subject_id),
        {where: certify_template(holder.index, PROTECTION)},
    )


def _granting(
    subject: TurnSubject, condition: ConditionKind
) -> tuple[TurnCharacter, str] | None:
    """The holder and feature giving *subject* Immunity to *condition* now:
    its own (Mindless Rage while raging; Courage or Devotion while it is not
    Incapacitated), or a covering holder's; ``None`` when none does."""
    from afterworlds.pipeline.rpg import rage

    for holder in _covering(subject):
        if holder.index is None:
            continue
        done = executable(holder)
        if (
            holder is subject
            and condition in _MINDLESS
            and MINDLESS_RAGE in done
            and rage.active(holder) is not None
        ):
            return holder, MINDLESS_RAGE
        for k in sorted(done & IMMUNITY.keys()):
            if IMMUNITY[k] is condition and active(holder):
                return holder, k
    return None


def immune(subject: TurnSubject, condition: ConditionKind) -> bool:
    """Whether a typed aura or Mindless Rage gives *subject* Immunity to
    *condition* now (:func:`_granting`)."""
    return _granting(subject, condition) is not None


def immunities(
    subjects: list[TurnSubject],
    possible: dict[tuple[str, str], frozenset[ConditionKind]],
) -> dict[str, dict[str, object]]:
    """The executed Immunities that change this operation for *subjects*:
    each Charmed or Frightened a subject already has (suppressed) or the
    operation could apply to it (*possible*), with the granting holder and
    its feature's certified digest, keyed ``kind:id``. Empty when none."""
    out: dict[str, dict[str, object]] = {}
    for subject in subjects:
        kind = "character" if isinstance(subject, TurnCharacter) else "creature"
        key = (kind, str(subject.subject_id))
        held = {c.condition for c in subject.stored.state.conditions or ()}
        found: dict[str, object] = {}
        for condition in sorted(
            (held | possible.get(key, frozenset())) & _MINDLESS, key=lambda c: c.value
        ):
            granted = _granting(subject, condition)
            if granted is None:
                continue
            holder, feature = granted
            assert holder.index is not None  # noqa: S101 - _granting read it
            where = (
                f"feature:{feature}"
                if holder is subject
                else f"character:{holder.subject_id}/{feature}"
            )
            found[condition.value] = {
                "holder": str(holder.subject_id),
                "suppressed": condition in held,
                "authorities": {where: certify_template(holder.index, feature)},
            }
        if found:
            out[f"{kind}:{subject.subject_id}"] = found
    return out


def _named(proposal: RollProposal) -> tuple[str, ...]:
    """The character ids *proposal*'s ``auras_in_range`` names, read where
    the service's check reads it (the selection's, else the proposal's)."""
    selection = (
        proposal.weapon_attack
        or proposal.creature_attack
        or proposal.creature_save_effect
    )
    refs = (
        selection.auras_in_range if selection is not None else proposal.auras_in_range
    )
    return tuple(str(r.subject_id) for r in refs or () if r.kind == "character")


def coverage(proposal: RollProposal) -> dict[str, frozenset[tuple[str, str]]]:
    """Each holder id *proposal*'s ``aura_coverage`` names, with exactly the
    subjects the GameMaster names its aura covering (an area effect's)."""
    area = proposal.creature_save_effect
    out: dict[str, frozenset[tuple[str, str]]] = {}
    for c in (area.aura_coverage if area is not None else None) or ():
        holder = str(c.holder.subject_id)
        if c.holder.kind != "character" or holder in out:
            raise AdjudicationRefusal(
                RefusalKind.INVALID_SELECTION,
                f"aura_coverage names {c.holder.kind} {holder} "
                + ("again" if holder in out else "as a save aura holder"),
            )
        out[holder] = frozenset((r.kind, str(r.subject_id)) for r in c.covers)
    return out


def cover(
    proposal: RollProposal,
    sheet: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    asked: frozenset[tuple[str, str]],
) -> tuple[TurnCharacter, dict[tuple[str, str], TurnSubject]]:
    """*sheet* and *subjects* with the aura holders the GameMaster named in
    *proposal*'s ``auras_in_range`` set as the ``aura_cover`` of the subjects
    the list was *asked* about (its savers, a no-save condition's target, a
    conditioned roller), for that operation alone; no other subject, so a
    list naming a holder for one creature never reaches another. A holder
    never covers itself this way (its own aura is its own). The ally path's
    checks (:func:`.bystanders.check_auras`) refuse a list that could cover
    two or more of them before any die, so a named holder covers one. A
    holder in ``aura_coverage`` (:func:`coverage`) covers only the asked
    subjects its entry names."""
    per_target = coverage(proposal)
    holders: list[tuple[TurnCharacter, frozenset[tuple[str, str]] | None]] = []
    for i in (*_named(proposal), *per_target):
        h = sheet if str(sheet.subject_id) == i else subjects.get(("character", i))
        if (
            isinstance(h, TurnCharacter)
            and h.index is not None
            and PROTECTION in _held(h)
        ):
            holders.append((h, per_target.get(i)))
    if not holders:
        return sheet, subjects

    def with_cover(subject: TurnSubject) -> TurnSubject:
        kind = "character" if isinstance(subject, TurnCharacter) else "creature"
        key = (kind, str(subject.subject_id))
        if key not in asked:
            return subject
        mine = tuple(
            h
            for h, only in holders
            if h.subject_id != subject.subject_id and (only is None or key in only)
        )
        return replace(subject, aura_cover=mine) if mine else subject

    out = {key: with_cover(s) for key, s in subjects.items()}
    covered_sheet = with_cover(sheet)
    assert isinstance(covered_sheet, TurnCharacter)  # noqa: S101 - same kind
    return covered_sheet, out


def mindless_entry(character: TurnCharacter) -> tuple[SheetEffect, ...]:
    """Entering Rage with Mindless Rage held ends a recorded Charmed or
    Frightened (*"If you're Charmed or Frightened when you enter your Rage,
    the condition ends on you"*). Untyped, with one recorded, it refuses:
    keeping it would be wrong, ending it unproven; so does a Barbarian whose
    sheet leaves the subclass that could hold it unchosen (#231 AC2)."""
    from afterworlds.pipeline.rpg.grants import refuse_unchosen_subclass

    if character.index is None:
        return ()
    ending = [
        c for c in character.stored.state.conditions or () if c.condition in _MINDLESS
    ]
    if not ending:
        return ()
    refuse_unchosen_subclass(
        character.index, character.stored.state, {MINDLESS_RAGE}.__contains__
    )
    if MINDLESS_RAGE not in _held(character):
        return ()
    if MINDLESS_RAGE not in executable(character):
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{MINDLESS_RAGE} ends the character's "
            f"{', '.join(sorted({c.condition.value for c in ending}))} on entering "
            "Rage and is not executable here",
        )
    return tuple(
        SheetEffect(
            target=c.condition.value,
            operation="clear_condition",
            value_json=json.dumps({"instance_id": c.instance_id}),
            subject_kind="character",
            subject_id=character.subject_id,
        )
        for c in ending
    )
