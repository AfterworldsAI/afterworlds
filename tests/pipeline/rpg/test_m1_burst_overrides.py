"""CRD Issue 15d (#231 M1): Burst of Ingenuity under overridden authority
(``review-15d-m1/m1-reactcert/`` residuals 1 and 2).

1. **A fall's save beside a spent sphinx.** Where an in-range sphinx's spent
   Reaction alone lets Relentless Rage's save roll, the fall certifies the
   Reaction rule through Slow Fall's existing ``slow_fall_reaction`` set
   (exactly ``glossary.reaction/reaction``): no new set, pin or version. A
   fall the sphinx does not bear on (off the map, beyond 30 feet, able and
   held anyway) reads nothing more.
2. **A house-ruled sphinx.** An incompatible certification of the sphinx's
   own reads (its template, behind ``creature_effects.remaining``) is no
   longer swallowed as "a use may be left": its own roll, or one it is named
   or placed in range of, refuses with that certification. A roll it does
   not bear on (stated out of range, beyond 30 feet) is unaffected.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.mapper.models import Token
from afterworlds.pipeline.rpg import burst, capability
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg import test_burst_of_ingenuity as b
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_m1_reactcert_certification import (
    _changed_reaction,
    _house_ruled,
    _incompatible,
)
from tests.pipeline.rpg.test_prose_holds import _mob, _roster, _stating

#: Squares from the landed mover at (0, 0): 5 feet and 35 feet.
NEAR, FAR = (1, 0), (7, 0)


def _tokens(fighter: Any, sphinx: Any, square: tuple[int, int] | None) -> list[Token]:
    out = [b._token(f"character:{fighter.sheet_id}", (0, 0))]
    if square is not None:
        out.append(b._token(f"creature:{sphinx.subject_id}", square))
    return out


def _ruled(fighter: Any) -> Any:
    """*fighter* whose binding overrides the Reaction rule."""
    assert fighter.index is not None
    return dataclasses.replace(fighter, index=_changed_reaction(fighter.index))


# ---------------------------------------------------------------------------
# 1. The fall's spent-Reaction read certifies the Reaction rule
# ---------------------------------------------------------------------------


def test_the_reused_set_is_exactly_the_reaction_rule() -> None:
    assert capability.FALL_RULES["slow_fall_reaction"] == (
        ("glossary.reaction", "reaction"),
    )


def test_a_fall_beside_a_spent_sphinx_refuses_a_house_ruled_reaction() -> None:
    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    spent = b._spent_reaction(_roster(fighter, sphinx, begun=fighter), sphinx)
    near = _tokens(fighter, sphinx, NEAR)
    burst.fall([sphinx], fighter, near, spent)  # the source: the save rolls
    _incompatible(lambda: burst.fall([sphinx], _ruled(fighter), near, spent))
    # Placed only coarsely, the spent read decides too.
    coarse = [*near[:1], b._token(f"creature:{sphinx.subject_id}", None)]
    _incompatible(lambda: burst.fall([sphinx], _ruled(fighter), coarse, spent))


@pytest.mark.parametrize(
    "case",
    ["off_map", "far", "uses_spent", "no_holder"],
)
def test_a_fall_the_spent_sphinx_does_not_bear_on_reads_no_reaction(
    case: str,
) -> None:
    """Under the same override, the fall plays where the sphinx does not
    bear on its save: nothing more is certified."""
    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    if case == "uses_spent":
        sphinx = b._sphinx(spent=2)
    spent = b._spent_reaction(_roster(fighter, sphinx, begun=fighter), sphinx)
    square = {"off_map": None, "far": FAR}.get(case, NEAR)
    holders = [] if case == "no_holder" else [sphinx]
    burst.fall(holders, _ruled(fighter), _tokens(fighter, sphinx, square), spent)


def test_an_able_sphinx_is_held_not_certified_under_the_override() -> None:
    """Unspent, the sphinx can answer: the save is held whatever the rule
    (the Reaction read does not decide it)."""
    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    roster = _roster(fighter, sphinx, begun=fighter)
    b._held(
        lambda: burst.fall(
            [sphinx], _ruled(fighter), _tokens(fighter, sphinx, NEAR), roster
        ),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )


def test_the_services_fall_check_certifies_through_the_same_path() -> None:
    from uuid import uuid4

    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService

    fighter, sphinx = b._fighter(), b._sphinx(spent=0)
    spent = b._spent_reaction(_roster(fighter, sphinx, begun=fighter), sphinx)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        aura_loader=lambda _story: [],
        template_loader=lambda _s, _k: [sphinx],
    )
    near = _tokens(fighter, sphinx, NEAR)
    service.fall_auras(uuid4(), fighter, near, spent, ())
    _incompatible(lambda: service.fall_auras(uuid4(), _ruled(fighter), near, spent, ()))


# ---------------------------------------------------------------------------
# 2. A house-ruled sphinx is refused by its certification where it bears
# ---------------------------------------------------------------------------


def test_a_house_ruled_sphinx_refuses_its_own_save_by_certification() -> None:
    fighter, dragon = b._fighter(), _wyrmling()
    ruled = _house_ruled(b._sphinx(spent=0))
    breath = _stating(_breath(dragon, ruled))
    _incompatible(lambda: b._play(fighter, [breath], dragon, ruled))


def test_a_check_beside_a_house_ruled_sphinx_refuses_only_where_it_bears() -> None:
    fighter = b._fighter()
    ruled = _house_ruled(b._sphinx(spent=0))

    def run(proposal: Any) -> Any:
        return b._play(fighter, [proposal], stored=(ruled,))

    named = _incompatible(lambda: run(_stating(b.CLIMB, ruled)))  # within 30 ft
    assert named.detail == burst._RULED  # noqa: SLF001 - Burst's, undisclosing
    b._undisclosed(named, ruled)  # noqa: SLF001
    # Unstated: its range is asked first (stating it then decides).
    b._held(lambda: run(b.CLIMB), RefusalKind.MISSING_STATE, ruled)
    # Stated out of range: the roll does not rest on its template.
    assert run(_stating(b.CLIMB)).roll.called


def test_a_house_ruled_sphinx_with_uses_spent_is_refused_by_certification() -> None:
    """Both uses recorded spent: on the source the named check rolls. With
    the template overridden its uses are uncertified: the certification
    refuses (no longer the hold, as ``m1-reactcert`` residual 2 found)."""
    fighter, sphinx = b._fighter(), b._sphinx(spent=2)
    climb = _stating(b.CLIMB, sphinx)
    assert b._play(fighter, [climb], stored=(sphinx,)).roll.called
    ruled = _house_ruled(sphinx)
    refusal = _incompatible(lambda: b._play(fighter, [climb], stored=(ruled,)))
    assert refusal.detail == burst._RULED  # noqa: SLF001


def test_one_house_ruled_sphinx_out_of_range_leaves_another_held() -> None:
    """Two sphinxes: the stated one in range is able (held); the house-ruled
    one is unnamed, so its certification does not decide the roll."""
    fighter = b._fighter()
    ruled, able = _house_ruled(b._sphinx(spent=0)), b._sphinx(spent=0)
    refusal = b._held(
        lambda: b._play(fighter, [_stating(b.CLIMB, able)], stored=(ruled, able)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        able,
    )
    assert refusal.kind is not RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_fall_beside_a_house_ruled_sphinx_refuses_only_in_range() -> None:
    fighter = b._fighter()
    ruled = _house_ruled(b._sphinx(spent=0))
    roster = _roster(fighter, ruled, begun=fighter)
    near = _incompatible(
        lambda: burst.fall([ruled], fighter, _tokens(fighter, ruled, NEAR), roster)
    )
    assert near.detail == burst._RULED  # noqa: SLF001
    # Spent in the encounter, it cannot answer: read before its uses, as on
    # the check path, the Reaction rule is certified instead and it rolls.
    spent = b._spent_reaction(roster, ruled)
    burst.fall([ruled], fighter, _tokens(fighter, ruled, NEAR), spent)
    burst.fall([ruled], fighter, _tokens(fighter, ruled, FAR), roster)
    burst.fall([ruled], fighter, _tokens(fighter, ruled, None), roster)


def test_other_refusals_of_the_uses_read_still_hold() -> None:
    """Unrecorded counters are not a certification: a use may be left, so
    the roll still holds (unchanged)."""
    fighter, wolf = b._fighter(), _mob("animals.wolf")
    unrecorded = b._sphinx()
    assert burst.standing(unrecorded, None, edges=False) is True
    b._held(
        lambda: b._play(fighter, [b.CLIMB], wolf, stored=(unrecorded,)),
        RefusalKind.MISSING_STATE,
        unrecorded,
    )
    ruled = _house_ruled(b._sphinx(spent=0))
    judged = burst.standing(ruled, None, edges=False)
    assert isinstance(judged, AdjudicationRefusal)
    assert judged.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
