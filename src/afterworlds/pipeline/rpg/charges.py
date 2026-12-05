"""How far a creature charged its target (issue #211 M2c3, ADR-015b 15b-46).

An attack's extra effect may turn on its attacker having "moved 20+ feet
straight toward" the target "immediately before the hit" (the rhinoceros's
Gore, the goat's Ram). In a mapped encounter code reads that from the route
the attacker actually travelled, never from the route it was meant to take:
after a swerve the attack is still legal, but without the extra effect.

The reading, surfaced for the Owner: the charge is the last stretch of the
route, from the attack back, whose every step goes the same way (straight)
and brings the attacker nearer the target (toward). A turn ends the stretch.
Distance is grid distance (every square, diagonal or not, 5 feet), between
the nearest squares of the two tokens. Pure; decides nothing else.
"""

from __future__ import annotations

from afterworlds.mapper.geometry import chebyshev
from afterworlds.mapper.models import FEET_PER_SQUARE, Square

__all__ = ["straight_toward_ft"]


def _apart(at: Square, footprint: int, target: tuple[Square, ...]) -> int:
    c, r = at
    mine = [(c + dc, r + dr) for dr in range(footprint) for dc in range(footprint)]
    return min(chebyshev(a, b) for a in mine for b in target)


def straight_toward_ft(
    route: tuple[Square, ...], footprint: int, target: tuple[Square, ...]
) -> int:
    """The feet of *route*'s last straight stretch toward *target*'s squares.

    *route* is the attacker's top-left square from where it set out to where
    it attacks from, and *footprint* its width in squares. 0 when it didn't
    move, or its last step turned or didn't bring it nearer."""
    if not target:
        raise ValueError("the target occupies no square")
    steps = 0
    way: tuple[int, int] | None = None
    for later, earlier in zip(route[::-1], route[-2::-1], strict=False):
        step = (later[0] - earlier[0], later[1] - earlier[1])
        if way is not None and step != way:
            break
        if _apart(later, footprint, target) >= _apart(earlier, footprint, target):
            break
        way = step
        steps += 1
    return steps * FEET_PER_SQUARE
