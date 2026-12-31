"""Post-roll rerolls: Heroic Inspiration and Halfling Luck (CRD Issue 15d,
#231 M1; ADR-015b Group 3 post-roll amendment).

* *Luck* (``character-origins.md``:291): "When you roll a 1 on the d20 of a
  D20 Test, you can reroll the die, and you must use the new roll." Free.
* *Heroic Inspiration* (``playing-the-game.md``:419): "you can expend it to
  reroll any die immediately after rolling it, and you must use the new
  roll." Any die the holder rolls, not only a d20.
* *Rerolls* (``playing-the-game.md``:413): with Advantage or Disadvantage,
  "you can reroll or replace only one die, not both. You choose which one."

Each executes only where C23 types it (``die_reroll``; Heroic Inspiration's
``resource_expenditure``; the one-die ``advantage_die_alteration_limit``).
Untyped, nothing is offered and the earlier contributor refusals stand.

The choice sits in the shared dice path (:class:`.steps.SequenceDice`): right
after a holder's die is drawn or submitted, before any caller sees it, so an
operation that rolls the holder's dice gets it without naming it, on the
holder's turn or off it. It is an ordinary result-triggered decision (ADR-015b
15b-35) and the new die an ordinary described roll of the same operation, so
persistence, replay, retry, rollback and both dice modes are the sequence's
own. Wiring fails closed: sequence dice never bound by :func:`bind` refuse a
character's die, other dice refuse a holder (:func:`preflight`, :func:`bind`),
and expenditure no record took fails the run.

* A shown roll asks. The prompt names the rolled faces and the roll's
  player-visible label only: never a target, a total or a hidden modifier.
* A hidden roll never asks or reveals. Luck, free and never worse for the
  roller, is taken. Heroic Inspiration is saved unless the holder's standing
  preference, set when Resourceful is gained, rerolls a natural 1 (#231).
* Luck rerolls a 1 on either d20 of Advantage/Disadvantage, before the kept
  die is selected again. Each ability rerolls a die at most once (the new roll
  must be used); after a reroll only that same die may be rerolled again, by
  another eligible ability, so both dice never change. (Either die and this
  chaining are Codex's SRD readings, awaiting Owner review; the hidden
  preference applies the Owner's standing acquisition-preference guidance.)
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any
from uuid import UUID

from afterworlds.models.enums import DiceSelectionRule, RollPurpose
from afterworlds.models.rpg import RollTerm, SheetEffect
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    RollRequest,
    selected_indices,
)

if TYPE_CHECKING:  # imported by the dice path: keep it free of service imports
    from afterworlds.models.dnd5e_state import Dnd5eCharacterState
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex
    from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "D20_TESTS",
    "HEROIC",
    "HEROIC_REF",
    "HIDDEN_NATURAL_1",
    "KEEP",
    "LUCK",
    "LUCK_REF",
    "LUCK_TRAIT",
    "ONE_DIE_REF",
    "REROLL_STRIDE",
    "Choice",
    "Holder",
    "Source",
    "announce",
    "automatic",
    "bind",
    "choices",
    "claim",
    "compose",
    "decision",
    "hidden_preference_offered",
    "warrior_gained",
    "warrior_preference_offered",
    "holder_of",
    "holders",
    "luck_executable",
    "preflight",
    "reroll_request",
    "spend",
    "spent",
]

HEROIC = "heroic_inspiration"
LUCK = "luck"
KEEP = "keep"
_HALFLING = "character_origins.halfling"
_D20_TESTS_RECORD = "play.d20_tests"
LUCK_TRAIT = (_HALFLING, LUCK)
LUCK_REF = f"{_HALFLING}/{LUCK}"
HEROIC_REF = f"{_D20_TESTS_RECORD}/{HEROIC}"
ONE_DIE_REF = f"{_D20_TESTS_RECORD}/rerolls"
_RESOURCEFUL = ("character_origins.human", "resourceful")
#: The standing hidden-roll preference value: spend Heroic Inspiration on a
#: natural 1 of a hidden D20 Test (``Dnd5eCharacterState``).
HIDDEN_NATURAL_1 = "reroll_natural_1"
#: The described purposes that are D20 Tests: Initiative is a Dexterity check
#: (``ABILITY_CHECK``), a death save a saving throw, a contest roll a check.
D20_TESTS = frozenset(
    {
        RollPurpose.ATTACK,
        RollPurpose.SAVING_THROW,
        RollPurpose.ABILITY_CHECK,
        RollPurpose.SKILL_CHECK,
        RollPurpose.CONTESTED,
    }
)
#: Never the holder's die: code's fair coin and a creature's Recharge.
_NOT_THE_HOLDERS = frozenset({RollPurpose.DETERMINATION, RollPurpose.RECHARGE})
#: A reroll's die index: ``REROLL_STRIDE * attempt + die``, apart from every
#: ordinary die of its operation.
REROLL_STRIDE = 1000


def _value(x: object) -> object:
    return getattr(x, "value", x)


def _family(fact: object) -> object:
    # Matched by family value: the C23 fact classes are schema 35's.
    return _value(getattr(fact, "FAMILY", None))


@dataclass(frozen=True)
class Source:
    """One typed reroll: an ability, whether it is a D20 Test's d20 only and
    the face it needs, and the digest of the component it rests on."""

    ability: str
    d20_test_only: bool
    on_face: int | None
    digest: str

    def applies(self, purpose: RollPurpose, sides: int, face: int) -> bool:
        if purpose in _NOT_THE_HOLDERS:
            return False
        if self.d20_test_only and (purpose not in D20_TESTS or sides != 20):
            return False
        return self.on_face is None or face == self.on_face


@dataclass(frozen=True)
class Holder:
    """What a subject may reroll after rolling."""

    subject: tuple[str, str]
    luck: Source | None = None
    #: Only while Heroic Inspiration is held.
    heroic: Source | None = None
    #: The standing hidden-roll preference (absent: save it).
    hidden_heroic: str | None = None
    authority: Mapping[str, str] = field(default_factory=dict)

    def source(self, ability: str) -> Source | None:
        return self.luck if ability == LUCK else self.heroic


@dataclass(frozen=True)
class Choice:
    """One way to reroll: an ability, the die's position in the pool and the
    face it shows."""

    ability: str
    position: int
    face: int

    @property
    def option_id(self) -> str:
        return f"{self.ability}:{self.position}"


def _refuse(kind: str, detail: str) -> Exception:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

    return AdjudicationRefusal(RefusalKind(kind), detail)


#: The one override set this path is certified alongside: the Owner-accepted
#: SRD 5.1 contest supplement S1 (ADR-015b Group 17), which adds
#: ``play.d20_tests/contest`` and touches nothing else. Content-derived, so a
#: changed S1 or any further override moves the set's identity or the
#: component's. Re-pin when the certified release changes.
_S1_OVERRIDE_SET = UUID("ffcb9a48-901a-5fe7-9e80-9054b05a9097")
_S1_CONTEST = (_D20_TESTS_RECORD, "contest")
_S1_CONTEST_SCHEMA_ID = "802ea03805060bb6d590a1d5a2d7343d4e6c672e8fe4659b2b5aaaf7cbd54ccb"  # noqa: E501  # pragma: allowlist secret


def _authentic_s1(index: AuthorityIndex) -> bool:
    """Whether *index* is the certified release with exactly S1 applied."""
    from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
    from afterworlds.services.dnd5e_state.authority import component_schema_id

    binding = index.binding
    contest = index.component(*_S1_CONTEST)
    return (
        (
            binding.package_uuid,
            binding.release_version,
            binding.mechanical_projection_uuid,
        )
        == CERTIFIED_RELEASE
        and binding.override_set_uuid == _S1_OVERRIDE_SET
        and index.overridden == frozenset({_D20_TESTS_RECORD})
        and contest is not None
        and component_schema_id(contest) == _S1_CONTEST_SCHEMA_ID
    )


def _certified(index: AuthorityIndex, record: str, key: str, component: Any) -> str:
    """The component's digest. It refuses when an override supplied or
    changed the component itself, or touched its record, unless the
    override is authentic S1 (another component of ``play.d20_tests``)."""
    from afterworlds.services.dnd5e_state.authority import component_schema_id

    changed = component.supplied_by_override_id is not None or any(
        f.supplied_by_override_id is not None for f in component.facts
    )
    if changed or (record in index.overridden and not _authentic_s1(index)):
        raise _refuse(
            "incompatible_certification",
            f"an override changed {record}/{key}; this adapter is certified "
            "against the accepted source records and supplement S1 only",
        )
    encoded = json.dumps([record, key, component_schema_id(component)])
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _source(
    index: AuthorityIndex, record: str, key: str, ability: str
) -> Source | None:
    """The typed reroll of ``record/key``, ``None`` while untyped; a shape
    this path does not execute refuses (as an untyped one would)."""
    component = index.component(record, key)
    rerolls = (
        []
        if component is None
        else [ef for ef in component.facts if _family(ef.fact) == "die_reroll"]
    )
    if not rerolls:
        # Untyped is no reroll; one an override suppressed or replaced away
        # refuses, since not every bind site runs under a certified
        # operation's fingerprint (the mover's fall die).
        if component is not None:
            _certified(index, record, key, component)
        elif record in index.overridden and not _authentic_s1(index):
            raise _refuse(
                "incompatible_certification",
                f"an override removed {record}/{key}; this adapter is certified "
                "against the accepted source records and supplement S1 only",
            )
        return None
    assert component is not None
    costs = [
        ef.fact for ef in component.facts if _family(ef.fact) == "resource_expenditure"
    ]
    fact = rerolls[0].fact
    context = _value(getattr(fact, "context", None))
    on_face = getattr(fact, "on_face", None)
    paid = [
        c
        for c in costs
        if _value(getattr(c, "resource", None)) == HEROIC
        and getattr(c, "expended", None) is True
    ]
    if (
        len(rerolls) != 1
        or rerolls[0].qualifier is not None
        or component.applies_when is not None
        or getattr(fact, "must_use_new_roll", None) is not True
        or context not in (None, "d20_test")
        or (on_face is not None and context is None)
        or len(paid) != len(costs)
        or len(paid) != (1 if ability == HEROIC else 0)
    ):
        raise _refuse(
            "unsupported_capability",
            f"{record}/{key} is typed in a shape this reroll does not execute",
        )
    _one_die(index)
    return Source(
        ability=ability,
        d20_test_only=context == "d20_test",
        on_face=on_face,
        digest=_certified(index, record, key, component),
    )


def _one_die(index: AuthorityIndex) -> None:
    """The Advantage/Disadvantage limit every reroll here obeys: one die,
    the roller's choice. A typed reroll without it refuses."""
    record, key = ONE_DIE_REF.split("/")
    component = index.component(record, key)
    limits = [
        ef.fact
        for ef in (component.facts if component else ())
        if _family(ef.fact) == "advantage_die_alteration_limit"
    ]
    if (
        component is None
        or len(limits) != 1
        or getattr(limits[0], "at_most_dice", None) != 1
        or getattr(limits[0], "roller_chooses", None) is not True
    ):
        raise _refuse(
            "missing_authority",
            f"{ONE_DIE_REF} must type the one-die limit before a reroll executes",
        )
    _certified(index, record, key, component)


def luck_executable(state_species: str | None, index: AuthorityIndex | None) -> bool:
    """Whether Luck is the subject's and typed, so the dice path executes it
    and the contributor guards skip it. Called before any die: an override
    or an unexecutable shape refuses here, not mid-turn."""
    if index is None or state_species != _HALFLING:
        return False
    return _source(index, _HALFLING, LUCK, LUCK) is not None


def hidden_preference_offered(index: AuthorityIndex, species: str | None) -> bool:
    """Whether the Heroic Inspiration hidden-roll preference is offered as
    the character gains it: Resourceful's typed Long Rest gain, with Heroic
    Inspiration's reroll typed (#231; set once, kept across rests)."""
    record, key = _RESOURCEFUL
    if species != record:
        return False
    component = index.component(record, key)
    gains = any(
        _family(ef.fact) == "heroic_inspiration_gain"
        for ef in (component.facts if component else ())
    )
    return gains and _source(index, _D20_TESTS_RECORD, HEROIC, HEROIC) is not None


_WARRIOR = ("classes.fighter.champion.heroic_warrior", "heroic_warrior")


def warrior_preference_offered(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> bool:
    """Whether the same preference is offered for Heroic Warrior (Champion,
    Fighter 10): gained with its turn-start gain typed
    (:func:`warrior_gained`) and Heroic Inspiration's reroll typed (#231)."""
    return warrior_gained(index, state) and (
        _source(index, _D20_TESTS_RECORD, HEROIC, HEROIC) is not None
    )


def warrior_gained(index: AuthorityIndex, state: Dnd5eCharacterState) -> bool:
    """Whether *state* has gained Heroic Warrior at the class level its own
    progression types, with its turn-start gain typed: the condition for its
    standing hidden-turn preference (#231)."""
    record, key = _WARRIOR
    gained = any(
        c.subclass_record_key is not None
        and record.startswith(c.subclass_record_key + ".")
        # The subclass must be its class's under the effective authority, so
        # a foreign class recording the Champion claims nothing (#231 AC2).
        and index.is_member(c.class_record_key, c.subclass_record_key)
        and any(
            e.entitlement_key == record and e.level <= c.level
            for e in index.progression(record)
        )
        for c in state.classes or ()
    )
    if not gained:
        return False
    component = index.component(record, key)
    return any(
        _family(ef.fact) == "heroic_inspiration_turn_gain"
        for ef in (component.facts if component else ())
    )


def holder_of(character: TurnCharacter) -> Holder | None:
    """The character's post-roll rerolls under its own binding, or ``None``."""
    index = character.index
    state = character.stored.state
    if index is None:
        return None
    species = state.species.record_key if state.species is not None else None
    luck = _source(index, _HALFLING, LUCK, LUCK) if species == _HALFLING else None
    heroic = (
        _source(index, _D20_TESTS_RECORD, HEROIC, HEROIC)
        if state.heroic_inspiration is True
        else None
    )
    if luck is None and heroic is None:
        return None
    authority = {
        **({f"source:{LUCK_REF}": luck.digest} if luck else {}),
        **({f"source:{HEROIC_REF}": heroic.digest} if heroic else {}),
    }
    return Holder(
        subject=("character", str(character.subject_id)),
        luck=luck,
        heroic=heroic,
        hidden_heroic=state.heroic_inspiration_hidden_reroll,
        authority=authority,
    )


def holders(
    actor: TurnCharacter, subjects: Mapping[tuple[str, str], TurnSubject]
) -> dict[tuple[str, str], Holder]:
    """Every character of the operation who can reroll, by subject key.

    #231 M2 (A-48, OD-M2-1): Heroic Inspiration is expended by a player
    character (``rules-glossary.md``:867), and the Turn's acting character
    is the story's one. Any other character (a classed companion, even
    acting in its own Turn, or an unregistered sheet) keeps its flag and is
    offered no Heroic Inspiration reroll; Halfling Luck has no such limit
    (``character-origins.md``:291), the GameMaster choosing a companion's
    (``SequenceDice.decide``).

    shortcut: in a companion's Turn the hero is no actor, so a hero's die
    there would be offered no Heroic Inspiration; pass the hero explicitly
    if a companion's Turn ever rolls the hero's dice."""
    from dataclasses import replace

    from afterworlds.services.dnd5e_state.turn import TurnCharacter

    found = {}
    for subject in (actor, *subjects.values()):
        if isinstance(subject, TurnCharacter):
            holder = holder_of(subject)
            if holder is not None and (
                subject.subject_id != actor.subject_id
                # A companion acting in its own Turn is the operation's actor
                # and still no player character (K-15).
                or subject.zero_hit_point_treatment is not None
            ):
                holder = (
                    None
                    if holder.luck is None
                    else replace(
                        holder,
                        heroic=None,
                        hidden_heroic=None,
                        authority={
                            k: v
                            for k, v in holder.authority.items()
                            if k != f"source:{HEROIC_REF}"
                        },
                    )
                )
            if holder is not None:
                found[holder.subject] = holder
    return found


def preflight(
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    *,
    sequences: bool,
) -> dict[tuple[str, str], Holder]:
    """Before any die of the turn: every holder, its overrides and shapes
    refused now. Without an action-resolution sequence nothing can ask or
    record a reroll, so a holder's turn refuses rather than roll without it."""
    found = holders(actor, subjects)
    if found and not sequences:
        raise _refuse(
            "unsupported_capability",
            "Heroic Inspiration or Luck can follow this turn's rolls, which "
            "needs an action-resolution sequence",
        )
    return found


def bind(
    dice: object, actor: TurnCharacter, subjects: Mapping[tuple[str, str], TurnSubject]
) -> None:
    """Give a sequence's dice the operation's holders, from the state the
    operation resolves against (an earlier operation's expenditure already
    applied). Other dice have no reroll path: a holder there is a defect the
    preflight missed, never a silent omission."""
    from afterworlds.pipeline.rpg.models import PreflightGapError

    found = holders(actor, subjects)
    dice = _source_of(dice)
    if hasattr(dice, "spent_effects"):
        dice.holders = found  # type: ignore[attr-defined]
    elif found:
        raise PreflightGapError(
            "a reroll holder's operation reached dice with no post-roll path"
        )


def spent(dice: object, operation: int) -> tuple[SheetEffect, ...]:
    """The Heroic Inspiration expended in *operation*, taken for its record
    (a run ending with any left untaken fails: ``SequenceDice.unclaimed``)."""
    found = getattr(_source_of(dice), "spent_effects", None)
    return tuple(found.pop(operation, ())) if isinstance(found, dict) else ()


def claim(record: Any, dice: object, operation: int) -> Any:
    """*record* (a ``ResolvedAdjudicationRecord``) carrying what *operation*'s
    rerolls took: the Heroic Inspiration expended, as its sheet effects, and
    each reroll with the face it replaced, in its backend-only provenance
    (``rerolls``). The original die is kept even where no ledger holds it."""
    spent_now = spent(dice, operation)
    found = getattr(_source_of(dice), "rerolled", None)
    taken = found.pop(operation, ()) if isinstance(found, dict) else ()
    update: dict[str, object] = {}
    if spent_now:
        update["sheet_effects"] = (*record.sheet_effects, *spent_now)
    if taken:
        provenance = json.loads(record.modifiers_json or "{}")
        update["modifiers_json"] = json.dumps(
            {**provenance, "rerolls": list(taken)}, sort_keys=True
        )
    return record.model_copy(update=update) if update else record


def _source_of(dice: object) -> object:
    """The dice source under any counting wrapper (``_inner``)."""
    while not hasattr(dice, "spent_effects") and hasattr(dice, "_inner"):
        dice = dice._inner
    return dice


def announce(
    request: RollRequest,
    holder: Holder | None,
    sides: int,
    *,
    heroic_left: bool,
    hidden: bool,
) -> RollRequest:
    """*request* with its post-roll options, for the snapshot: what the
    player is told can follow the roll, and what makes a pool's faces
    required. A hidden roll offers Heroic Inspiration only under the standing
    preference, and only on a D20 Test's d20."""
    if holder is None or request.roller != holder.subject:
        return request
    offered: list[tuple[str, str, str]] = []
    luck = holder.luck
    if luck is not None and luck.applies(request.purpose, sides, luck.on_face or 1):
        offered.append((LUCK, LUCK_REF, "After rolling, reroll a 1 on the d20 (Luck)"))
    heroic = holder.heroic
    if (
        heroic is not None
        and heroic_left
        and heroic.applies(request.purpose, sides, 1)
        and (
            not hidden
            or (
                holder.hidden_heroic == HIDDEN_NATURAL_1
                and request.purpose in D20_TESTS
                and sides == 20
            )
        )
    ):
        offered.append(
            (
                HEROIC,
                HEROIC_REF,
                "After rolling, you may expend Heroic Inspiration to reroll one die",
            )
        )
    return replace(request, post_roll=tuple(offered)) if offered else request


def choices(
    holder: Holder,
    purpose: RollPurpose,
    term: RollTerm,
    values: tuple[int, ...],
    allowed: frozenset[str],
    only: int | None = None,
) -> tuple[Choice, ...]:
    """The rerolls open now among the *allowed* abilities (announced on the
    instruction, not yet used on this die), one per ability and distinct
    face; *only* the die already rerolled once something was. A die Luck can
    reroll is not also offered to Heroic Inspiration: the free reroll does
    the same."""
    positions = [only] if only is not None else _first_of_each(values)
    out: list[Choice] = []
    for ability in (LUCK, HEROIC):
        source = holder.source(ability)
        if ability not in allowed or source is None:
            continue
        taken = {c.position for c in out}
        out += [
            Choice(ability, i, values[i])
            for i in positions
            if i not in taken and source.applies(purpose, term.sides, values[i])
        ]
    return tuple(out)


def _first_of_each(values: tuple[int, ...]) -> list[int]:
    seen: set[int] = set()
    out = []
    for i, v in enumerate(values):
        if v not in seen:
            seen.add(v)
            out.append(i)
    return out


def automatic(
    found: tuple[Choice, ...], holder: Holder, purpose: RollPurpose, sides: int
) -> Choice | None:
    """A hidden roll's reroll, taken without asking: Luck; else Heroic
    Inspiration on a D20 Test's natural 1 under the standing preference."""
    luck = next((c for c in found if c.ability == LUCK), None)
    if luck is not None or holder.hidden_heroic != HIDDEN_NATURAL_1:
        return luck
    if purpose not in D20_TESTS or sides != 20:
        return None
    return next((c for c in found if c.ability == HEROIC and c.face == 1), None)


#: The question's closing line: a reroll is optional, and final once taken.
FINAL = " If you reroll, you must use the new result."
#: The closing line sequences stored before the owner playtest (#231 M2); a
#: decision stored with it still replays, and its record keeps it.
LEGACY_FINAL = " A reroll must be used."


def reproduces(stored: str, built: str) -> bool:
    """Whether a stored question's *stored* prompt is *built*, either as
    asked now or as asked before :data:`FINAL`'s wording."""
    return stored == built or (
        built.endswith(FINAL) and stored == built[: -len(FINAL)] + LEGACY_FINAL
    )


def decision(
    holder: Holder,
    label: str,
    term: RollTerm,
    values: tuple[int, ...],
    found: tuple[Choice, ...],
) -> DecisionRequest:
    """The player's post-roll question: the faces and the roll's own label,
    nothing else of the roll."""
    die = f"d{term.sides}"
    faces = ", ".join(str(v) for v in values)
    shown = (
        f"Your {die} shows {faces}" if len(values) == 1 else f"Your {die}s show {faces}"
    )
    note = (
        " You can reroll only one of them."
        if term.selection_rule is not DiceSelectionRule.SUM_ALL
        else ""
    )
    options = [
        DecisionOption(
            c.option_id,
            (
                f"Reroll the {die} showing {c.face} (Luck)"
                if c.ability == LUCK
                else f"Expend Heroic Inspiration to reroll the {die} showing {c.face}"
            ),
            (spend(holder),) if c.ability == HEROIC else (),
        )
        for c in found
    ]
    options.append(DecisionOption(KEEP, "Keep the roll", ()))
    refs = {LUCK_REF if c.ability == LUCK else HEROIC_REF for c in found}
    if note:
        refs.add(ONE_DIE_REF)
    return DecisionRequest(
        decider=holder.subject,
        prompt=f"{label}: {shown}.{note}{FINAL}",
        options=tuple(options),
        source_refs=tuple(sorted(refs)),
    )


def reroll_request(
    request: RollRequest, choice: Choice, sides: int
) -> tuple[str, RollRequest]:
    """The new die: one die of the same size, the same roller, purpose and
    visibility; no modifier, target or natural outcome of its own (the
    operation's result is the composed pool)."""
    what = "Luck" if choice.ability == LUCK else "Heroic Inspiration"
    return f"1d{sides}", RollRequest(
        purpose=request.purpose,
        roller=request.roller,
        label=f"{request.label}: reroll ({what})",
        source_refs=(LUCK_REF if choice.ability == LUCK else HEROIC_REF,),
        hidden=request.hidden,
    )


def compose(
    term: RollTerm, values: tuple[int, ...], position: int, new: int
) -> tuple[tuple[int, ...], int]:
    """The pool with the die at *position* replaced by *new*, and its kept
    total selected again under the term's own rule."""
    if not 0 <= position < len(values) or not 1 <= new <= term.sides:
        raise ValueError(f"no die {position} to replace with {new}")
    out = values[:position] + (new,) + values[position + 1 :]
    kept = selected_indices(out, term.selection_rule, term.keep_count)
    return out, sum(out[i] for i in kept)


def spend(holder: Holder) -> SheetEffect:
    """Heroic Inspiration expended: the holder's flag set false."""
    _, subject_id = holder.subject
    return SheetEffect(
        target="heroic_inspiration",
        operation="set",
        value_json="false",
        subject_kind="character",
        subject_id=UUID(subject_id),
    )
