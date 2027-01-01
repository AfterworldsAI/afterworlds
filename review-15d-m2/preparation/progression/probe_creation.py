"""Read-only differential: what ``rpg_setup._judge`` says about a Paladin or
Ranger level 1 when only ``spell_access`` changes. Prints JSON; writes nothing.

``_judge`` needs a database session for its binding, so ``judge()`` below
mirrors its body after the index is built (rpg_setup.py ``_judge``: from
``validate_character`` to the open-choice failures), on the offline C27 index.
``fidelity()`` refuses to run if ``_judge``'s source no longer has the calls
and the ``failures +=`` count mirrored here.

The base sheet is the test builder's (Elf Sage, 7 maximum HP), so it carries
failures unrelated to spells. Every failure is printed, none filtered; the
claim the matrix makes rests only on ``added``/``removed`` against that base.

Run from the repository root:
    python review-15d-m2/preparation/progression/probe_creation.py
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(ROOT / "src")

from afterworlds.ingestion.mechanical.representation import DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import (  # noqa: E402
    Dnd5eCharacterState,
    GrantSource,
    SpellAccess,
)
from afterworlds.pipeline.rpg import (  # noqa: E402
    armor_class_legality,
    feat_legality,
    fighting_style,
    mastery_legality,
    proficiency_legality,
    sheet_legality,
    trait_legality,
)
from afterworlds.services import rpg_setup as setup  # noqa: E402
from afterworlds.services.dnd5e_state.validation import (  # noqa: E402
    character_readiness,
    validate_character,
)
from tests.services.dnd5e_state.builders import legal_character, real_index  # noqa: E402

CALLS = (
    "validate_character(index, state) + character_readiness(index, state)",
    "sheet_legality.hit_point_failures(index, state)",
    "proficiency_legality.grant_failures(index, state)",
    "armor_class_legality.failures(index, state)",
    "trait_legality.failures(index, state)",
    "sheet_legality.derived_failures(index, state)",
    "eligibility_failures(index, state)",
    "order_role_failures(index, state)",
    "mastery_legality.failures(index, state)",
    "fighting_style.failures(index, state)",
    "feat_legality.blocking(index, state)",
    "feat_legality.starting_xp_failures(index, state)",
    "feat_legality.choices(index, state)",
)


def fidelity() -> None:
    src = inspect.getsource(setup._judge)
    missing = [c for c in CALLS if c not in src]
    assert not missing, f"rpg_setup._judge changed; mirror is stale: {missing}"
    assert src.count("failures +=") == 12, "rpg_setup._judge's failure terms changed"


def judge(index, state: Dnd5eCharacterState) -> list[str]:  # type: ignore[no-untyped-def]
    """``_judge``'s problems for *state* as a proposal, untruncated."""
    state = Dnd5eCharacterState.model_validate(state.model_dump(mode="json"))
    problems = [f"{f}: preference set" for f in setup.PLAYER_PREFERENCES if getattr(state, f) is not None]
    failures = validate_character(index, state) + character_readiness(index, state)
    if sheet_legality.hit_point_rules(index) is not None:
        failures += sheet_legality.hit_point_failures(index, state)
    elif state.hit_point_gains is not None:
        problems.append("hit_point_gains: no Hit Point rule")
    failures += proficiency_legality.grant_failures(index, state)
    failures += armor_class_legality.failures(index, state)
    failures += trait_legality.failures(index, state)
    failures += sheet_legality.derived_failures(index, state)
    failures += setup.eligibility_failures(index, state)
    failures += setup.order_role_failures(index, state)
    failures += tuple(f for f in mastery_legality.failures(index, state) if f.code is not setup.FailureCode.MISSING_STATE)
    failures += tuple(f for f in fighting_style.failures(index, state) if f.code is not setup.FailureCode.MISSING_STATE)
    failures += feat_legality.blocking(index, state)
    failures += feat_legality.starting_xp_failures(index, state)
    failures += tuple(f"open {c.kind} choice from {c.source}" for c in feat_legality.choices(index, state))  # type: ignore[assignment]
    return problems + [f if isinstance(f, str) else f"{f.code.value} {f.path}: {f.detail[:120]}" for f in failures]


def access(cls: str, spells: list[tuple[str, str]]) -> tuple[SpellAccess, ...]:
    return tuple(
        SpellAccess(pool_id=f"{cls}:spells", spell_record_key=key, mode=mode, source=GrantSource(record_key=cls))
        for key, mode in spells
    )


def main() -> None:
    fidelity()
    index = real_index()
    out: dict[str, object] = {"projection": str(index.binding.mechanical_projection_uuid)}
    for cls, legal in (
        ("classes.paladin", ["spells.heroism", "spells.searing_smite"]),
        ("classes.ranger", ["spells.cure_wounds", "spells.ensnaring_strike"]),
    ):
        base = legal_character(index, cls, 1, hit_die=DieSize.D10)
        before = judge(index, base)
        variants = {
            "empty": (),
            "two_legal_prepared": access(cls, [(k, "prepared") for k in legal]),
            "fireball_always_prepared": access(cls, [("spells.fireball", "always_prepared")]),
            "six_prepared": access(cls, [(k, "prepared") for k in legal] * 3),
        }
        rows: dict[str, object] = {}
        for name, spells in variants.items():
            try:
                after = judge(index, base.model_copy(update={"spell_access": spells}))
            except Exception as exc:  # noqa: BLE001 - report, never hide
                rows[name] = f"PROBE ERROR {type(exc).__name__}: {exc}"
                continue
            rows[name] = {
                "added": sorted(set(after) - set(before)),
                "removed": sorted(set(before) - set(after)),
            }
        out[f"{cls}@1"] = {
            "base_spell_access": [(a.spell_record_key, a.mode) for a in base.spell_access or ()],
            "base_problems_unrelated": before,
            "variants_vs_base": rows,
        }
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
