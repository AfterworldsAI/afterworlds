"""Committed movement (issue #211 M2c3, ADR-015b 15b-46 and 15b-42).

Movement a roster entry bundles into one effect is committed: it never asks
"keep going?", and at an interruption it keeps its declared route and goes on
as far as the mover, the entry's terms and the scene allow. Committed
movement is named only here, each entry citing its record (Owner,
2026-11-28); movement no entry names is ordinary.

Executed: the Centaur Trooper's Trampling Charge (``monsters.centaur.
centaur_trooper`` › ``bonus_actions``): *"The centaur moves up to its Speed
without provoking Opportunity Attacks and can move through the spaces of
Medium or smaller creatures. Each creature whose space the centaur enters is
targeted once by the following effect."* Its terms, as executed:

* **its own movement.** The entry grants a move of up to the centaur's Speed.
  It is the entry's movement, not the movement of the centaur's turn, so it
  spends none of that and the centaur may still move as usual (an
  engineering reading of "moves up to its Speed" in a Bonus Action, surfaced
  with the PR);
* **no Opportunity Attacks** (15b-42's exemption list); a Ready still fires;
* **through Medium or smaller creatures.** On the map a token's footprint
  fixes its size only from Large up: a one-square token holds a Tiny, Small
  or Medium creature (``play.combat`` › ``creature_size``), so the centaur
  may pass through any one-square token, whichever side it is on. Their
  spaces are still Difficult Terrain unless the creature is an ally or Tiny
  (``play.combat`` › ``moving_around``); the map can't tell a Tiny creature,
  so it is priced as Difficult Terrain. It can't end its move there;
* **the save for each creature entered.** The creatures whose spaces the move
  entered are the effect's targets, in the order it entered them. They are
  entered one after another, not at the same time, so each is rolled for on
  its own (the "roll once" rule is for targets saving "at the same time",
  playing-the-game.md › "Damage against Multiple Targets").

Not executed yet: the Unicorn's Charging Horn (a Legendary Action) and the
Gelatinous Cube's Engulf (it engulfs). Both refuse.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from afterworlds.mapper.models import Snapshot, Square, Token, token_squares
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature

__all__ = ["COMMITTED", "NOT_YET", "Terms", "entered", "is_committed", "terms"]


@dataclass(frozen=True)
class Terms:
    """What a committed entry grants, as code executes it."""

    template: str
    entry: str
    #: The record and component that print it.
    record: str
    #: A token this many squares across, or smaller, may be passed through
    #: whichever side it is on (one square: Medium or smaller).
    through_footprint: int
    exempt_from_opportunity_attacks: bool


COMMITTED: dict[tuple[str, str], Terms] = {
    ("monsters.centaur.centaur_trooper", "Trampling Charge"): Terms(
        template="monsters.centaur.centaur_trooper",
        entry="Trampling Charge",
        record="monsters.centaur.centaur_trooper › bonus_actions",
        through_footprint=1,
        exempt_from_opportunity_attacks=True,
    ),
}

#: The other committed entries ADR-015b 15b-46 names, and why each refuses.
NOT_YET: dict[tuple[str, str], str] = {
    ("monsters.unicorn.unicorn", "Charging Horn"): (
        "is a Legendary Action, and Legendary Actions are not executable yet"
    ),
    ("monsters.gelatinous_cube.gelatinous_cube", "Engulf"): (
        "engulfs, which is not executable yet"
    ),
}


def _template(creature: TurnCreature) -> str:
    return str(creature.stored.state.template_record_key)


def is_committed(creature: TurnCreature, entry: str) -> bool:
    """Whether *entry* of *creature* is committed movement code executes."""
    return (_template(creature), entry) in COMMITTED


def terms(creature: TurnCreature, entry: str) -> Terms:
    """*entry*'s terms, or a typed refusal: only a listed entry's movement
    is committed, and only an executed one moves."""
    key = (_template(creature), entry)
    found = COMMITTED.get(key)
    if found is not None:
        return found
    why = NOT_YET.get(key)
    if why is not None:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY, f"{key[0]}/{entry} {why}"
        )
    raise AdjudicationRefusal(
        RefusalKind.INVALID_SELECTION,
        f"{key[0]}/{entry} grants no committed movement; leave entry out for "
        "an ordinary move",
    )


def entered(
    truth: Snapshot, mover: Token, travelled: Sequence[Square]
) -> tuple[Token, ...]:
    """The tokens whose spaces *mover*'s footprint entered along
    *travelled*, in the order it first entered each. One it already shared a
    square with where it set out is not entered."""

    def cover(square: Square) -> set[Square]:
        return set(token_squares(mover.model_copy(update={"square": square})))

    if not travelled:
        return ()
    others = [
        t for t in truth.tokens if t.token_id != mover.token_id and t.square is not None
    ]
    start = cover(travelled[0])
    seen = {t.token_id for t in others if start.intersection(token_squares(t))}
    found: list[Token] = []
    for square in travelled[1:]:
        here = cover(square)
        for t in others:
            if t.token_id not in seen and here.intersection(token_squares(t)):
                seen.add(t.token_id)
                found.append(t)
    return tuple(found)
