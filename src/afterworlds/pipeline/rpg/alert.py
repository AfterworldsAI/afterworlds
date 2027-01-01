"""The Alert feat's Initiative benefits -- CRD Issue 15d (#231) M2.

``feats.md``:25-29, typed (since C28) as two ``feat_rule`` facts:

* **Initiative Proficiency** (``initiative_add_proficiency_bonus``): "When you
  roll Initiative, you can add your Proficiency Bonus to the roll." Adding it
  only ever helps, so it is always added and nobody is asked
  (:func:`executed`, read by :func:`.checks._prepared`).
* **Initiative Swap** (``initiative_swap_with_willing_ally``): "Immediately
  after you roll Initiative, you can swap your Initiative with the Initiative
  of one willing ally in the same combat. You can't make this swap if you or
  the ally has the Incapacitated condition." Offered when an encounter
  starts, after every die and before the order is fixed (:func:`plan`,
  :func:`swap`). The allies are the party's characters in that start (the
  hero and the open classed companions); a creature's allegiance is not
  recorded, so none is offered.

Who decides (OD-M2-1, A-41): the hero's swap is the Sojourner's, a
companion's the GameMaster's, and an ally's willingness is that ally's
controller's (the GameMaster's for a companion; the GameMaster choosing a
companion's swap with another companion answers for both). A hidden start
never asks the Sojourner: the hero's standing preference
(``Dnd5eCharacterState.alert_hidden_initiative``, set at setup) decides, and
absent (every earlier sheet) the hero neither swaps nor agrees to a swap.
With ``take_higher`` the hero swaps with the ally holding the highest
Initiative above the hero's, and agrees to a swap that raises the hero's.

Each combatant is in at most one swap, and every combatant keeps exactly one
place: a swap exchanges two numbers and never adds a turn. Ties after a swap
are ordered by the GameMaster's tie order, as every tie is. Equal
Initiatives offer no swap: exchanging them changes nothing.

Both facts must be typed for either to run; otherwise Alert stays a refused
Initiative contributor, so a typed bonus never silently drops the swap.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import ConditionKind, FeatRuleFact
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.rpg import SubjectRef
from afterworlds.pipeline.rpg import conditions
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = [
    "ALERT",
    "TAKE_HIGHER",
    "Ally",
    "Holder",
    "executed",
    "holds",
    "plan",
    "swap",
    "typed",
]

ALERT = "feats.alert"
_RULES = (
    ("initiative_proficiency", "initiative_add_proficiency_bonus"),
    ("initiative_swap", "initiative_swap_with_willing_ally"),
)
SOURCE = f"{ALERT}/initiative_swap"
#: ``Dnd5eCharacterState.alert_hidden_initiative``: take the higher Initiative.
TAKE_HIGHER: Literal["take_higher"] = "take_higher"
_KEEP = "keep_initiative"
_WILLING, _UNWILLING = "willing", "unwilling"


def holds(state: Dnd5eCharacterState) -> bool:
    return any(f.feat_record_key == ALERT for f in state.feats or ())


def typed(index: AuthorityIndex) -> bool:
    """Whether both of Alert's Initiative rules are typed as this runtime
    executes them. One typed alone is not: Alert then stays refused. A rule
    typed in another shape refuses."""
    from afterworlds.pipeline.rpg.defense import facts_of

    found = 0
    for component, rule in _RULES:
        facts = [
            f for f in facts_of(index, ALERT, component) if isinstance(f, FeatRuleFact)
        ]
        if not facts:
            continue
        held = index.component(ALERT, component)
        if (
            len(facts) != 1
            or facts[0].rule != rule
            or (held is not None and held.applies_when is not None)
        ):
            raise AdjudicationRefusal(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{ALERT}/{component} is typed in a shape Initiative does not "
                "execute",
            )
        found += 1
    return found == len(_RULES)


def executed(
    state: Dnd5eCharacterState, index: AuthorityIndex
) -> dict[str, str] | None:
    """Alert's authority when its holder's Initiative executes it (the
    Proficiency Bonus added, the swap offered at an encounter's start), or
    ``None`` when not held or not typed (then it stays refused)."""
    if not holds(state) or not typed(index):
        return None
    return {f"feat:{ALERT}": certify_template(index, ALERT)}


@dataclass(frozen=True)
class Ally:
    ref: SubjectRef
    name: str
    companion: bool
    #: The hero's standing hidden-Initiative preference (``None`` for a
    #: companion, which holds none).
    prefers: str | None


@dataclass(frozen=True)
class Holder:
    ally: Ally
    #: Every party character in this start who could be swapped with, read
    #: before any die (an Incapacitated one is left out).
    allies: tuple[Ally, ...]
    #: The holder has the Incapacitated condition: no swap is offered.
    incapacitated: bool
    authorities: dict[str, str]


def _key(ref: SubjectRef) -> tuple[str, str]:
    return ref.kind, str(ref.subject_id)


def _incapacitated(character: TurnCharacter) -> bool:
    # A bar, not a prerequisite: one an earlier operation might give counts.
    assert character.index is not None
    return any(
        e.condition is ConditionKind.INCAPACITATED
        for e in conditions.effective(character, character.index)
    )


def _ally(ref: SubjectRef, character: TurnCharacter) -> Ally:
    companion = character.zero_hit_point_treatment is not None
    return Ally(
        ref=ref,
        name=character.stored.character_name,
        companion=companion,
        prefers=(
            None
            if companion
            else getattr(character.stored.state, "alert_hidden_initiative", None)
        ),
    )


def plan(
    party: Sequence[tuple[SubjectRef, TurnCharacter]], hero: TurnCharacter
) -> tuple[Holder, ...]:
    """Each Alert holder among *party* (the characters of a start, in its
    tie order), the hero first, with the allies it could swap with. Read
    before any die; pure."""
    out: list[Holder] = []
    for ref, character in sorted(
        party, key=lambda p: p[1].subject_id != hero.subject_id
    ):
        assert character.index is not None
        authorities = executed(character.stored.state, character.index)
        if authorities is None:
            continue
        out.append(
            Holder(
                ally=_ally(ref, character),
                allies=tuple(
                    _ally(r, c)
                    for r, c in party
                    if c.subject_id != character.subject_id and not _incapacitated(c)
                ),
                incapacitated=_incapacitated(character),
                authorities=authorities,
            )
        )
    return tuple(out)


def _ask(
    dice: object, decider: Ally, prompt: str, options: list[tuple[str, str]]
) -> str | None:
    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide

    return decide(
        dice,
        DecisionRequest(
            decider=_key(decider.ref),
            prompt=prompt,
            options=tuple(DecisionOption(i, label, ()) for i, label in options),
            source_refs=(SOURCE,),
        ),
    )


def _choose(
    holder: Holder,
    allies: list[Ally],
    totals: Mapping[tuple[str, str], int],
    dice: object,
    hidden: bool,
) -> tuple[Ally | None, str]:
    """The ally *holder* swaps with, or ``None``, and who chose."""
    mine = totals[_key(holder.ally.ref)]
    if hidden and not holder.ally.companion:
        if holder.ally.prefers != TAKE_HIGHER:
            return None, "standing_preference"
        higher = [a for a in allies if totals[_key(a.ref)] > mine]
        best = max(higher, key=lambda a: totals[_key(a.ref)], default=None)
        return best, "standing_preference"
    chosen = _ask(
        dice,
        holder.ally,
        f"{holder.ally.name} rolled {mine} for Initiative. Swap Initiative with "
        "one willing ally (Alert)?",
        [
            *(
                (
                    f"swap:{a.ref.subject_id}",
                    f"Swap with {a.name} ({totals[_key(a.ref)]})",
                )
                for a in allies
            ),
            (_KEEP, f"Keep {mine}"),
        ],
    )
    by = "gamemaster" if holder.ally.companion else "player"
    return next((a for a in allies if chosen == f"swap:{a.ref.subject_id}"), None), (
        by if chosen is not None else "not_asked"
    )


def _willing(
    holder: Holder,
    ally: Ally,
    totals: Mapping[tuple[str, str], int],
    dice: object,
    hidden: bool,
) -> tuple[bool, str]:
    """Whether *ally* agrees, and who answered for it."""
    mine, theirs = totals[_key(holder.ally.ref)], totals[_key(ally.ref)]
    if ally.companion and holder.ally.companion:
        return True, "gamemaster"  # one controller chose the swap for both
    if hidden and not ally.companion:
        return ally.prefers == TAKE_HIGHER and mine > theirs, "standing_preference"
    answer = _ask(
        dice,
        ally,
        f"{holder.ally.name} (Alert) offers to swap Initiative: {ally.name} would "
        f"act on {mine} instead of {theirs}. Is {ally.name} willing?",
        [(_WILLING, "Willing: swap"), (_UNWILLING, "Not willing")],
    )
    return answer == _WILLING, "gamemaster" if ally.companion else "player"


def swap(
    holders: Sequence[Holder],
    totals: dict[tuple[str, str], int],
    dice: object,
    hidden: bool,
) -> list[dict[str, object]]:
    """Each holder's swap, in order, applied to *totals* in place, with its
    record. A later holder sees earlier swaps' totals; nobody swaps twice."""
    records: list[dict[str, object]] = []
    swapped: set[tuple[str, str]] = set()
    for holder in holders:
        me = _key(holder.ally.ref)
        record: dict[str, object] = {
            "feature": SOURCE,
            "holder": holder.ally.ref.model_dump(mode="json"),
            "authorities": holder.authorities,
        }
        records.append(record)
        if holder.incapacitated:
            record["result"] = "incapacitated"
            continue
        if me in swapped:
            record["result"] = "already_swapped"
            continue
        allies = [
            a
            for a in holder.allies
            if _key(a.ref) not in swapped and totals[_key(a.ref)] != totals[me]
        ]
        unwilling: list[dict[str, object]] = []
        while allies:
            chosen, by = _choose(holder, allies, totals, dice, hidden)
            record["chosen_by"] = by
            if chosen is None:
                break
            agreed, answered = _willing(holder, chosen, totals, dice, hidden)
            if not agreed:
                unwilling.append(
                    {
                        "ally": chosen.ref.model_dump(mode="json"),
                        "answered_by": answered,
                    }
                )
                allies.remove(chosen)
                continue
            them = _key(chosen.ref)
            record |= {
                "result": "swapped",
                "ally": chosen.ref.model_dump(mode="json"),
                "willing_by": answered,
                "before": {"holder": totals[me], "ally": totals[them]},
            }
            totals[me], totals[them] = totals[them], totals[me]
            swapped |= {me, them}
            break
        if unwilling:
            record["unwilling"] = unwilling
        record.setdefault(
            "result", "kept" if "chosen_by" in record else "no_eligible_ally"
        )
    return records
