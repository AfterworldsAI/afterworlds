"""Trace the authority reads of a Sojourner's fall (#231 M1 certification).

Wraps ``AuthorityIndex.record`` / ``.component`` and writes, per branch, the
(record, component) pairs ``fall_preflight`` and ``fall_record`` read
(``*``: the whole record, as ``defense.facts_of`` reads it) to
``trace_reads.out.txt``. Diagnostic: it shows which branch reads which
records; the component sets pinned in ``capability.FALL_RULES`` also follow
from the code (the damage procedure, Relentless Rage's save, the reroll
path). Run from the repository root (one line):

    venv/Scripts/python.exe
        review-15d-m1/m1-playtest-cert/trace/trace_reads.py
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "trace_reads.out.txt"


def main() -> None:
    sys.path[:0] = [str(REPO / "src"), str(REPO)]
    import afterworlds

    if not Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src"):
        raise SystemExit(f"afterworlds is imported from {afterworlds.__file__}")
    from afterworlds.models.dnd5e_state import DeathState
    from afterworlds.pipeline.rpg import falls
    from afterworlds.services.dnd5e_state.authority import AuthorityIndex
    from tests.pipeline.rpg.test_falls_c24 import Deciding, fall, monk, wearing, wizard

    log: set[tuple[str, str]] = set()
    record, component = AuthorityIndex.record, AuthorityIndex.component

    def traced_record(self: Any, key: str) -> Any:
        log.add((key, "*"))
        return record(self, key)

    def traced_component(self: Any, record_key: str, component_key: str) -> Any:
        log.add((record_key, component_key))
        return component(self, record_key, component_key)

    AuthorityIndex.record = traced_record  # type: ignore[method-assign]
    AuthorityIndex.component = traced_component  # type: ignore[method-assign]
    lines: list[str] = []

    def run(name: str, mover: Any, rolled: Any, dice: Any = None) -> None:
        log.clear()
        try:
            falls.fall_preflight(mover, rolled.depth_ft, rolled.expression, prone=True)
            _, view = falls.fall_record(rolled, mover, gm_cheating=False, dice=dice)
            out = view.player_facing_summary
        except Exception as exc:  # noqa: BLE001
            out = f"REFUSED {exc}"
        lines.append(f"== {name}: {out}")
        lines.extend(f"   {r} / {c}" for r, c in sorted(log))

    zero = monk(3, hp=0)
    state = zero.stored.state.model_copy(
        update={
            "death_state": DeathState(successes=0, failures=0, stable=False, dead=False)
        }
    )
    at_zero = dataclasses.replace(
        zero, stored=dataclasses.replace(zero.stored, state=state)
    )
    run("damaged", monk(3, hp=30), fall(30, 9, encounter=False))
    run("drop to 0", monk(3, hp=8), fall(30, 10, encounter=False))
    run("massive", monk(3, hp=5), fall(200, 60, encounter=False))
    run("at 0", at_zero, fall(30, 9, encounter=False))
    run("ring", wearing(wizard()), fall(30, 9))
    used, declined = Deciding(falls.USE_SLOW_FALL), Deciding(falls.FULL_DAMAGE)
    run("slow fall used", monk(4), fall(60, 25, encounter=False), used)
    run("slow fall declined", monk(4), fall(60, 25, encounter=False), declined)
    OUT.write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
