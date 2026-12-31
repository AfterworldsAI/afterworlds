"""Which creatures a committed move enters (issue #211 M2c3, ADR-015b
15b-46): the Centaur Trooper's Trampling Charge targets "each creature whose
space the centaur enters", once, in the order it entered them."""

from __future__ import annotations

from afterworlds.mapper import coords
from afterworlds.mapper.models import Snapshot, Token
from afterworlds.pipeline.rpg import committed
from tests.mapper.test_flight_contract import ground


def _token(token_id: str, at: str, footprint: int = 1) -> Token:
    return Token(
        token_id=token_id,
        glyph=token_id[0].upper(),
        ref=f"creature:{token_id}",
        side="hostile",
        square=coords.parse(at),
        footprint=footprint,
    )


def _snap(*tokens: Token) -> Snapshot:
    return ground().model_copy(update={"tokens": tokens})


def _route(*labels: str) -> tuple[tuple[int, int], ...]:
    return tuple(coords.parse(label) for label in labels)


CENTAUR = _token("centaur", "F5", footprint=2)


def test_each_creature_is_entered_once_in_route_order() -> None:
    a, b = _token("a", "C5"), _token("b", "E6")
    found = committed.entered(
        _snap(CENTAUR, a, b), CENTAUR, _route("F5", "E5", "D5", "C5", "B5")
    )
    # E6 is under the footprint from E5 on; C5 from C5 on (C5 to D6).
    assert [t.token_id for t in found] == ["b", "a"]


def test_a_creature_it_starts_beside_or_over_is_not_entered() -> None:
    under = _token("under", "G6")  # inside the start footprint
    found = committed.entered(_snap(CENTAUR, under), CENTAUR, _route("F5", "E5"))
    assert found == ()


def test_no_route_enters_no_one() -> None:
    assert committed.entered(_snap(CENTAUR), CENTAUR, ()) == ()
