"""#231 M1 (m1-magic): every ordinary Magic Resistance holder through four
production routes, written to ``sweep.out`` beside this file.

Routes: the Sphinx of Valor's Third Roar (labelled magical,
``monsters-A-Z.md``:16154), a Black Dragon Wyrmling's Acid Breath and a
Fighter's Topple (both nonmagical), and a death save under character
treatment (no forcing effect). Each line: the d20 expressions requested and
whether Magic Resistance appears in the record, or the refusal.

Run from the repository root::

    venv\\Scripts\\python.exe review-15d-m1/m1-magic/sweep.py
"""

import json
import pathlib
import sys
import warnings

warnings.simplefilter("ignore")
sys.path[:0] = ["src", "."]

from afterworlds.pipeline.rpg import lifecycle  # noqa: E402
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter  # noqa: E402
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal  # noqa: E402
from tests.pipeline.rpg.test_ac1_contributor_comparison import (  # noqa: E402
    _creature as spec_creature,
)
from tests.pipeline.rpg.test_creature_attacks import _medium_wizard  # noqa: E402
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling  # noqa: E402
from tests.pipeline.rpg.test_magic_resistance import (  # noqa: E402
    HOLDERS,
    SPHINX,
    _Dice,
    _roar,
)
from tests.pipeline.rpg.test_masteries import STAFF, _fighter  # noqa: E402
from tests.pipeline.rpg.test_weapon_attacks import (  # noqa: E402
    _creature,
    _proposal,
    _run,
)

HP = 300  # no route's damage drops a holder (no zero-HP branch)


def _attempt(fn, t):  # type: ignore[no-untyped-def]
    try:
        return fn(t)
    except AdjudicationRefusal as r:
        return f"REFUSED {r.kind.value}: {r.detail[:110]}"


def _d20s(dice: _Dice) -> list[str]:
    return [c for c in dice.calls if "d20" in c]


def roar(t: str) -> str:
    dice = _Dice((3, 18))
    r = _roar(_creature(SPHINX, hp=200), _creature(t, hp=HP), dice)
    return f"{_d20s(dice)} {'MR' if 'Magic Resistance' in json.dumps(r) else '-'}"


def breath(t: str) -> str:
    dice = _Dice((20,))
    dragon, target = _wyrmling(), _creature(t, hp=HP)
    rec = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, target),
        _medium_wizard(),
        None,
        dice.mock,
        False,
        {("creature", str(s.subject_id)): s for s in (dragon, target)},
    )
    return f"{_d20s(dice)} {'MR' if 'Magic Resistance' in rec.modifiers_json else '-'}"


def topple(t: str) -> str:
    target = _creature(t, hp=HP)
    dice = _Dice((20,), (10,))  # a natural 20 hits every AC; then the save
    rec = _run(
        _fighter("quarterstaff", items=(STAFF,)),
        target,
        _proposal(target, STAFF, mastery=True),
        dice.mock,
    )
    return f"{_d20s(dice)} {'MR' if 'Magic Resistance' in rec.modifiers_json else '-'}"


def death(t: str) -> str:
    c = spec_creature(
        {"creature": t, "hp": 100, "down": True, "treatment": "character"}
    )
    p = lifecycle.prepare(c)
    return f"{p.expression} adv={list(p.advantage_sources)}"


lines = [
    f"{t:42} {'LR' if HOLDERS[t] else '  '} {name:6} {_attempt(fn, t)}"
    for t in sorted(HOLDERS)
    for name, fn in (
        ("roar", roar),
        ("breath", breath),
        ("topple", topple),
        ("death", death),
    )
]
out = pathlib.Path(__file__).with_name("sweep.out")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print(f"{len(HOLDERS)} holders; written to {out}")
