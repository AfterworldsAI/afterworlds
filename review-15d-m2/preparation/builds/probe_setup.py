"""Read-only dry run: existing product helpers over the M2 build vectors' values.

Asks the checkout's own option and refusal functions what they offer or say
for each vector's choices, and compares that with ``check_builds.py``. Calls no
route, database, test suite or writer; adds no rule. Writes only
``setup_probe.json`` beside this file.

Starting sheets come from ``tests/services/dnd5e_state/builders.py``
(``legal_character``: Elf Sage, 7 maximum HP, its proficiency cohort filled).
Each section swaps in only the vector values it names, so findings about the
rest of the sheet are builder artifacts and are not reported.

Run from the repository root:
    python -I review-15d-m2/preparation/builds/probe_setup.py
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "venv/Lib/site-packages"), str(HERE)]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(ROOT / "src"), afterworlds.__file__

import check_builds as cb  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize  # noqa: E402
from afterworlds.models.dnd5e_state import (  # noqa: E402
    AbilityAdjustment,
    Dnd5eAbilityScores,
    Dnd5eCharacterState,
    GrantSource,
    OriginSelection,
)
from afterworlds.pipeline.rpg import advancement, feat_legality, fighting_style  # noqa: E402
from afterworlds.pipeline.rpg import mastery_legality as ml  # noqa: E402
from afterworlds.services.dnd5e_state.validation import tool_variant_failure, tool_variants  # noqa: E402
from tests.services.dnd5e_state.builders import (  # noqa: E402
    legal_character,
    real_index,
    rebackgrounded,
)

DIE = {"barbarian": DieSize.D12, "fighter": DieSize.D10, "paladin": DieSize.D10,
       "ranger": DieSize.D10, "monk": DieSize.D8, "rogue": DieSize.D8}


def guarded(fn):  # type: ignore[no-untyped-def]
    """A probe error is reported in place, never hidden or fatal."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - diagnostic
        return f"PROBE ERROR {type(exc).__name__}: {exc} @ {traceback.extract_tb(exc.__traceback__)[-1].lineno}"


def model_shape(index):  # type: ignore[no-untyped-def]
    """What the setup proposal (``Dnd5eCharacterState``, rpg_setup.py:243) can carry."""
    base = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    dump = base.model_dump(mode="json")
    tried = {}
    for field, value in (("items", ["equipment.armor.chain_mail"]), ("starting_equipment_option", "A"),
                         ("ability_score_method", "standard_array"), ("weapon_masteries", ["equipment.weapons.greatsword"])):
        try:
            Dnd5eCharacterState.model_validate({**dump, field: value})
            tried[field] = "accepted"
        except ValidationError as exc:
            tried[field] = exc.errors()[0]["msg"]
    # How the product's own edit paths record a mastery and a Fighting Style (the fields they change).
    cleared = base.model_copy(update={"choices": tuple(
        c for c in base.choices or () if c.source.component_key != "weapon_mastery")})
    kinds = sorted(o.key for c in ml.choices(index, cleared) for o in c.options)
    picks = tuple(k for k in kinds if k.split(":")[-1] in ("equipment.weapons.greatsword",
                                                            "equipment.weapons.flail", "equipment.weapons.javelin"))
    styled_from = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    style_key = next(o.key for c in fighting_style.choices(index, styled_from) for o in c.options
                     if o.key.endswith("feats.great_weapon_fighting"))
    return {"state_fields": sorted(Dnd5eCharacterState.model_fields),
            "extra": Dnd5eCharacterState.model_config.get("extra"),
            "proposal_with_invented_field": tried,
            "mastery_edit_records": changed(cleared, ml.edited(index, cleared, picks, ())[0]),
            "fighting_style_edit_records": changed(styled_from,
                                                   fighting_style.edited(index, styled_from, (style_key,), ())[0])}


def changed(before, after):  # type: ignore[no-untyped-def]
    """The top-level fields an edit changed, with the entries it added (abridged)."""
    a, b = before.model_dump(mode="json"), after.model_dump(mode="json")
    out = {}
    for field in sorted(set(a) | set(b)):
        if a.get(field) != b.get(field):
            old = a.get(field) or []
            added = [x for x in (b.get(field) or []) if x not in old] if isinstance(b.get(field), list) else b.get(field)
            out[field] = json.dumps(added, default=str)[:400]
    return out


def mastery(index, check, v, opts):  # type: ignore[no-untyped-def]
    cls = v["class_key"]
    base = legal_character(index, cls, 1, hit_die=DIE[cls.split(".")[1]])
    # The builder fills each Weapon Mastery; drop its records so the choice reopens.
    cleared = base.model_copy(update={"choices": tuple(
        c for c in base.choices or () if c.source.component_key != "weapon_mastery")})
    offered = ml.choices(index, cleared)
    keys = sorted(o.key for c in offered for o in c.options)
    weapons = sorted(w for w in opts["weapons"] if w != "note" and any(k.split(":")[-1] == w for k in keys))
    picks = v["levels"][0].get("masteries", [])
    # The checker's admitted kinds: each weapon in place of the first pick, judged by the
    # per-kind codes only (a collision with the vector's other picks is not admission).
    per_kind = ("mastery_not_proficient", "mastery_not_melee", "mastery_not_granted")
    admitted = sorted(
        w for w in opts["weapons"] if w != "note" and picks and not {
            x for x in check.run(cb.patched(v, [[["levels", 0, "masteries"], [w, *picks[1:]]]]))
            if x in per_kind})
    mapped = tuple(k for p in picks for k in keys if k.split(":")[-1] == p)
    if not picks:
        verdict = "no pick"
    elif len(mapped) < len(picks):
        verdict = f"not offered: {sorted(set(picks) - {k.split(':')[-1] for k in mapped})}"
    else:
        verdict = guarded(lambda: (ml.edited(index, cleared, mapped, ())[1] and "accepted") or "nothing changed")
    return {"sample_key": keys[:1], "product_offers": [(c.kind, c.remaining) for c in offered],
            "product_weapons": len(weapons),
            "checker_admits": len(admitted), "same_set": weapons == admitted if picks else None,
            "only_product": sorted(set(weapons) - set(admitted)), "only_checker": sorted(set(admitted) - set(weapons)),
            "vector_picks": picks, "vector_picks_through_product_edit": verdict}


def tools(index, v):  # type: ignore[no-untyped-def]
    out = {}
    for pick in (v["background"].get("tool_choice"), v.get("class_tool_choice")):
        if pick:
            rec = pick["record"]
            comp = rec.rsplit(".", 1)[-1]
            product = sorted(t.value for t in tool_variants(index, rec, comp))
            out[rec] = {"product": product, "checker_oracle_same": product == sorted(cb_oracle.variants(rec)),
                        "vector_variant": pick["variant"],
                        "tool_variant_failure": tool_variant_failure(index, rec, comp, pick["variant"])}
    return out or "no tool choice"


def style(index, v):  # type: ignore[no-untyped-def]
    pick = v.get("fighting_style")
    if not pick:
        return "no Fighting Style"
    cls = v["class_key"]
    state = legal_character(index, cls, pick["level"], hit_die=DIE[cls.split(".")[1]])
    offered = fighting_style.choices(index, state)
    keys = sorted(o.key for c in offered for o in c.options)
    key = next((k for k in keys if k.endswith(pick["key"]) or pick["key"] in k), None)
    verdict = guarded(lambda: fighting_style.edited(index, state, (key,), ())[1] and "accepted") if key else "not offered"
    return {"level": pick["level"], "offered": len(keys), "vector": pick["key"], "offered_key": key,
            "through_product_edit": verdict,
            "offers_by_kind": {c.kind: len(c.options) for c in offered},
            "non_feat_offers": [k for k in keys if ":feat:" not in k]}


def totals(v, upto: int) -> dict[str, int]:
    t = dict(v["base_scores"]["scores"])
    for a, n in v["background"]["increases"].items():
        t[a] += n
    for lv in v["levels"][:upto - 1]:
        for a, n in (lv.get("feat") or {}).get("increases", {}).items():
            t[a] += n
    return t


def scored(index, state, v, bg):  # type: ignore[no-untyped-def]
    """*state* with the vector's background, base scores and background increases recorded."""
    state = rebackgrounded(index, state, bg)
    kept = tuple(a for a in state.ability_adjustments or () if a.source.record_key != bg)
    inc = tuple(AbilityAdjustment(ability=AbilityScore(a), amount=n,
                                  source=GrantSource(record_key=bg, component_key="ability_scores"))
                for a, n in v["background"]["increases"].items())
    return state.model_copy(update={"ability_scores": Dnd5eAbilityScores(**v["base_scores"]["scores"]),
                                    "ability_adjustments": (*kept, *inc)})


def level_4_feat(index, v):  # type: ignore[no-untyped-def]
    lv4 = v["levels"][3]
    feat = lv4.get("feat")
    cls = v["class_key"]
    sub = next((lv["subclass"] for lv in v["levels"] if lv.get("subclass")), None)
    state = scored(index, legal_character(index, cls, 4, subclass=sub, hit_die=DIE[cls.split(".")[1]]),
                   v, v["background"]["key"])
    offered = [c for c in feat_legality.choices(index, state) if c.kind == "feat"]
    keys = sorted(o.key for c in offered for o in c.options)
    hit = next((k for k in keys if feat["key"] in k), None) if feat else None
    return {"vector_feat": feat and feat["key"], "feat_choices": len(offered), "options": len(keys),
            "offered_key": hit, "grappler_offered": any("feats.grappler" in k for k in keys)}


def level_1_scores(index, v):  # type: ignore[no-untyped-def]
    """The setup judges that read scores, increases and the background feat (rpg_setup.py:289-291)."""
    cls = v["class_key"]
    state = scored(index, legal_character(index, cls, 1, hit_die=DIE[cls.split(".")[1]]), v, v["background"]["key"])
    found = (*feat_legality.failures(index, state), *feat_legality.blocking(index, state),
             *feat_legality.starting_xp_failures(index, state))
    return sorted({f"{f.code.value} {f.path}: {f.detail[:140]}" for f in found}) or "no finding"


def gains(index, check, v):  # type: ignore[no-untyped-def]
    """Table membership (checker) beside the product's real verdict, species as the vector's."""
    check.run(v)
    table = check.derived["gate"]
    cls = v["class_key"]
    sub = next((lv["subclass"] for lv in v["levels"] if lv.get("subclass")), None)
    out = {}
    for level in range(2, 6):
        def real(level: int = level) -> str:
            state = legal_character(index, cls, level - 1, subclass=sub if level - 1 >= 3 else None,
                                    hit_die=DIE[cls.split(".")[1]])
            state = state.model_copy(update={"species": OriginSelection(record_key=v["species"]["key"])})
            return advancement.gain_refusal(index, state, cls) or "advances"
        verdict = guarded(real)
        out[str(level)] = {"table": table[str(level)], "gain_refusal": verdict,
                           "agrees": (verdict == "advances") == (table[str(level)] == "table_admits")}
    return out


def species_witness(index):  # type: ignore[no-untyped-def]
    """Gains the class row admits, taken by a species SPECIES_LEVEL_GRANTS refuses at that character level."""
    out = {}
    for cls, level, sub, species in (("classes.fighter", 5, "classes.fighter.champion", "character_origins.dragonborn"),
                                     ("classes.rogue", 5, "classes.rogue.thief", "character_origins.elf"),
                                     ("classes.barbarian", 3, None, "character_origins.tiefling")):
        def real(cls=cls, level=level, sub=sub, species=species) -> str:  # type: ignore[no-untyped-def]
            state = legal_character(index, cls, level - 1, subclass=sub if level - 1 >= 3 else None,
                                    hit_die=DIE[cls.split(".")[1]])
            state = state.model_copy(update={"species": OriginSelection(record_key=species)})
            return advancement.gain_refusal(index, state, cls) or "advances"
        out[f"{cls}@{level} as {species}"] = guarded(real)
    return out


#: Control id -> the product helper that judges it (the rest are not run here).
PRODUCT_JUDGE = {
    "ctl.background_off_list": "level_1_scores", "ctl.background_pattern": "level_1_scores",
    "ctl.standard_array_not_permutation": "level_1_scores", "ctl.point_cost_over_27": "level_1_scores",
    "ctl.grappler_below_13": "level_4_feat",
    "ctl.rogue_mastery_unproficient": "mastery", "ctl.barbarian_ranged_mastery": "mastery",
    "ctl.fighter_four_masteries_at_1": "mastery", "ctl.monk_mastery": "mastery",
    "ctl.paladin_style_at_1": "style", "ctl.rogue_style": "style",
    "ctl.tool_variant_unknown": "tools", "ctl.tool_variant_wrong_tool": "tools",
}


def controls(index, check, opts, by_id):  # type: ignore[no-untyped-def]
    ctls = json.loads((HERE / "invalid.json").read_text(encoding="utf-8"))["controls"]
    out = {}
    for c in ctls:
        judge = PRODUCT_JUDGE.get(c["id"])
        if judge is None:
            continue
        v = cb.patched(by_id[c["base"]], c["patch"])
        run = {"level_1_scores": lambda: level_1_scores(index, v),
               "level_4_feat": lambda: {"grappler_offered": level_4_feat(index, v)["grappler_offered"]},
               "mastery": lambda: mastery(index, check, v, opts)["vector_picks_through_product_edit"],
               "style": lambda: (lambda s: s if isinstance(s, str) else s["through_product_edit"])(style(index, v)),
               "tools": lambda: tools(index, v)}[judge]
        out[c["id"]] = {"checker": c["codes"], "product": guarded(run)}
    return out


def main() -> None:
    global cb_oracle
    index = real_index()
    cb_oracle = cb.Oracle(cb.ORACLE)
    assert cb_oracle.sha == cb.ORACLE_SHA
    opts = json.loads((HERE / "options.json").read_text(encoding="utf-8"))
    vecs = json.loads((HERE / "vectors.json").read_text(encoding="utf-8"))["vectors"]
    check = cb.Check(cb_oracle, opts, cb.runtime_tables())
    out: dict[str, object] = {"projection": str(index.binding.mechanical_projection_uuid),
                              "model": guarded(lambda: model_shape(index)), "vectors": {}}
    for v in vecs:
        out["vectors"][v["id"]] = {  # type: ignore[index]
            "level_1_scores_and_background": guarded(lambda: level_1_scores(index, v)),
            "mastery": guarded(lambda: mastery(index, check, v, opts)),
            "tools": guarded(lambda: tools(index, v)),
            "fighting_style": guarded(lambda: style(index, v)),
            "level_4_feat": guarded(lambda: level_4_feat(index, v)),
            "gains": guarded(lambda: gains(index, check, v)),
        }
    by_id = {v["id"]: v for v in vecs}
    out["species_refusal_witness"] = species_witness(index)
    out["controls_through_product"] = controls(index, check, opts, by_id)
    out["gains_agree_with_table"] = all(g["agrees"] for r in out["vectors"].values()  # type: ignore[union-attr]
                                        if isinstance(r["gains"], dict) for g in r["gains"].values())
    text = json.dumps(out, indent=1, default=str)
    (HERE / "setup_probe.json").write_text(text + "\n", encoding="utf-8")
    print(text)


cb_oracle: cb.Oracle

if __name__ == "__main__":
    main()
