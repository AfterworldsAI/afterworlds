"""Offline check of the M2 build fixtures (CRD Issue 15d, #231).

Stdlib only; run from anywhere with ``python -I <this file>``. Reads the
pinned C27 oracle JSON, the SRD Markdown and four runtime modules (parsed with
``ast``, never imported), then for every vector in ``vectors.json``:
recomputes scores, Hit Points, AC, Speed, Proficiency Bonus, resources, slots,
skills, saves, masteries and gold from source facts and compares them with the
fixture's claims; checks every anchor phrase; and recomputes today's gate and
contributor listings from the checkout. Each control in ``invalid.json`` must
fail with exactly its named codes. Exit status 1 on any discrepancy.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRD = ROOT / "docs/sources/community/dnd-5e-srd-markdown"
RPG = ROOT / "src/afterworlds/pipeline/rpg"
ORACLE = (
    ROOT
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
# The C27 digest is pinned once, in the inventory lane's expected.json; the oracle's
# bytes are hashed on read and must equal it.
ORACLE_SHA = json.loads((HERE.parent / "inventory/expected.json").read_text(encoding="utf-8"))[
    "oracle_sha256"
].removeprefix("sha256:")
SCHEMA = "5d-representation-schema-39"
ABILITIES = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
HEAVY_ARMOR_SPEED_PENALTY = 10  # equipment.md:455 (prose); C27 types only strength_minimum


def mod(score: int) -> int:
    return (score - 10) // 2


# --- sources -----------------------------------------------------------------


class Oracle:
    def __init__(self, path: Path) -> None:
        raw = path.read_bytes()
        self.sha = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw)
        self.schema = data["representation_schema"]["version"]
        rep = data["representation"]
        self.kinds = {r["semantic_key"]: r["kind"] for r in rep["records"]}
        self.comps = {(c["record_key"], c["semantic_key"]): c for c in rep["components"]}
        self.by_record: dict[str, list[dict]] = {}
        for c in rep["components"]:
            self.by_record.setdefault(c["record_key"], []).append(c)
        self.entries = [  # every progression_entry, wherever it sits
            f for c in rep["components"] for f in c["facts"] if f.get("family") == "progression_entry"
        ]

    def facts(self, record: str, component: str | None = None, family: str | None = None) -> list[dict]:
        comps = [self.comps[(record, component)]] if component else self.by_record.get(record, [])
        return [f for c in comps if c for f in c["facts"] if family is None or f.get("family") == family]

    def one(self, record: str, component: str | None, family: str) -> dict:
        found = self.facts(record, component, family)
        assert len(found) == 1, (record, component, family, len(found))
        return found[0]

    def quantity(self, cls: str, key: str, level: int) -> int | None:
        """The latest stated quantity at or below *level*, under the bare counter
        key or the feature key (Action Surge states 1 only at Fighter 2)."""
        rows = sorted((f["level"], f["quantity"]) for f in self.facts(cls, "progression", "progression_entry")
                      if f["entitlement_key"] in (key, f"{cls}.{key}") and f["level"] <= level and f["quantity"] is not None)
        return rows[-1][1] if rows else None

    def gained(self, prefix: str, level: int) -> set[str]:
        """Feature keys under *prefix* gained by *level* (subclass features included)."""
        return {f["entitlement_key"] for f in self.entries
                if f["entitlement_key"].startswith(prefix + ".") and f["level"] <= level}

    def gain_level(self, key: str) -> int:
        return min(f["level"] for f in self.entries if f["entitlement_key"] == key)

    def typed(self, c: dict) -> bool:
        """Facts on the component or on any of its options (tool variants sit on options)."""
        return bool(c["facts"]) or any(op.get("facts") for op in c["options"])

    def variants(self, record: str) -> set[str]:
        """A tool's typed kinds, read across its component and options as
        ``validation.tool_variants`` does (validation.py:343)."""
        c = self.comps.get((record, record.rsplit(".", 1)[-1]))
        facts = [*(c["facts"] if c else ()), *(f for op in (c["options"] if c else ()) for f in op.get("facts", ()))]
        return {v for f in facts if f.get("family") == "tool_variants" for v in f["variants"]}


def srd_or_root(path: str) -> Path:
    return ROOT / path if "/" in path else SRD / path


_LINES: dict[Path, list[str]] = {}


def line(path: Path, n: int) -> str:
    if path not in _LINES:
        _LINES[path] = path.read_text(encoding="utf-8").split("\n")
    lines = _LINES[path]
    return lines[n - 1] if 0 < n <= len(lines) else ""


def anchor_ok(anchor: str) -> bool:
    m = re.fullmatch(r"([\w./-]+):(\d+)#(.+)", anchor)
    return bool(m) and m.group(3) in line(srd_or_root(m.group(1)), int(m.group(2)))


def _assigned(module: Path, name: str) -> ast.expr:
    for node in ast.parse(module.read_text(encoding="utf-8")).body:
        target = node.target if isinstance(node, ast.AnnAssign) else (
            node.targets[0] if isinstance(node, ast.Assign) else None)
        if isinstance(target, ast.Name) and target.id == name and node.value is not None:
            return node.value
    raise KeyError(f"{module.name}:{name}")


def _members(value: ast.expr) -> set:
    """Constant members of ``frozenset({...})``, a set or a dict's keys."""
    if isinstance(value, ast.Call):
        value = value.args[0]
    elts = value.keys if isinstance(value, ast.Dict) else value.elts  # type: ignore[attr-defined]
    return {ast.literal_eval(e) for e in elts}


def enum_values(module: Path) -> dict[str, set[str]]:
    """``StrEnum`` classes in *module*: name -> member values."""
    out = {}
    for node in ast.parse(module.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.ClassDef) and any(getattr(b, "id", "") == "StrEnum" for b in node.bases):
            out[node.name] = {s.value.value for s in node.body
                              if isinstance(s, ast.Assign) and isinstance(s.value, ast.Constant)}
    return out


ENUMS: dict[str, set[str]] = {}


def runtime_tables() -> dict:
    ENUMS.update(enum_values(ROOT / "src/afterworlds/models/dnd5e_vocabulary.py"))
    ENUMS["ToolVariant"] = enum_values(ROOT / "src/afterworlds/ingestion/mechanical/representation.py")["ToolVariant"]
    adv = RPG / "advancement.py"
    subs = _assigned(adv, "REVIEWED_SUBCLASSES")
    assert isinstance(subs, ast.Dict)
    return {
        "reviewed_levels": _members(_assigned(adv, "REVIEWED_LEVELS")),
        "reviewed_subclasses": {
            ast.literal_eval(k): _members(v.elts[1])  # type: ignore[attr-defined]
            for k, v in zip(subs.keys, subs.values, strict=True)
        },
        "species_grants": ast.literal_eval(_assigned(adv, "SPECIES_LEVEL_GRANTS")),
        "attack": _members(_assigned(RPG / "attacks.py", "ATTACK_CONTRIBUTORS")),
        "check": _members(_assigned(RPG / "checks.py", "CHECK_CONTRIBUTING_FEATURES"))
        | {f"{r}/{c}" for r, c in _members(_assigned(RPG / "checks.py", "CHECK_CONTRIBUTING_TRAITS"))},
        "initiative": _members(_assigned(RPG / "checks.py", "INITIATIVE_CONTRIBUTORS")),
        "save": _members(_assigned(RPG / "saves.py", "SAVE_CONTRIBUTORS")),
        "armor_class": _members(_assigned(RPG / "defense.py", "ARMOR_CLASS_CONTRIBUTORS")),
    }


def package_text(anchor: str, option: str) -> str:
    """The text of option *option* ('A', 'B', 'C') on an anchored equipment line."""
    m = re.fullmatch(r"([\w./-]+):(\d+)#.+", anchor)
    assert m, anchor
    text = re.sub(r"<[^>]+>", "", line(srd_or_root(m.group(1)), int(m.group(2))))
    found = re.search(rf"\({option}\) (.*?)(?:; (?:or )?\([A-C]\)|$)", text)
    assert found, (anchor, option)
    return found.group(1)


def package_gold(text: str) -> int:
    found = re.findall(r"(\d+) GP", text)
    assert len(found) == 1, text
    return int(found[0])


def point_costs() -> dict[int, int]:
    """The Ability Score Point Costs table (character-creation.md:310-347)."""
    nums = [int(x) for n in range(312, 348) for x in re.findall(r"<td>(\d+)</td>", line(SRD / "character-creation.md", n))]
    assert len(nums) == 16, nums
    return {s: c for i in range(0, 16, 4) for s, c in ((nums[i], nums[i + 1]), (nums[i + 2], nums[i + 3]))}


# --- one vector ---------------------------------------------------------------


class Check:
    def __init__(self, o: Oracle, opts: dict, rt: dict) -> None:
        self.o, self.opts, self.rt = o, opts, rt
        self.costs = point_costs()
        rows = o.facts("character_creation.level_advancement", "character_advancement", "character_advancement_row")
        self.xp = {r["level"]: r["experience_points"] for r in rows}
        self.bands = o.facts("play.proficiency.proficiency_bonus", "proficiency_bonus_bands", "proficiency_bonus_band")

    def pb(self, level: int) -> int:
        return next(b["bonus"] for b in self.bands if (b.get("minimum") or 1) <= level <= b["maximum"])

    def run(self, v: dict) -> list[str]:  # noqa: C901 - one linear pass, read top to bottom
        o, codes = self.o, []
        err = codes.append
        cls, species, bg = v["class_key"], v["species"]["key"], v["background"]["key"]
        tool_picks = [t for t in (v["background"].get("tool_choice"), v.get("class_tool_choice")) if t]
        for key in [cls, species, bg, *v["items"], v.get("armor"), v.get("species", {}).get("versatile_feat"),
                    v.get("fighting_style", {}).get("key"), *[t["record"] for t in tool_picks],
                    *[lv.get("subclass") for lv in v["levels"]], *[lv.get("feat", {}).get("key") for lv in v["levels"]]]:
            if key and key not in o.kinds:
                err(f"unknown_record:{key}")
        core = (cls, "core_traits")
        # Origin and tool variants: the code's vocabularies (C27 types few of them).
        species_row = next(s for s in self.opts["species"] if s["key"] == species)
        for c_key, value in v["species"].get("choices", {}).items():
            if value not in ENUMS[species_row["variants"][c_key]]:
                err("species_variant")
        for t in tool_picks:
            if t["variant"] not in o.variants(t["record"]):  # per tool, not the whole enum
                err("tool_variant")
        for dep in v["spell_dependencies"]:
            if not anchor_ok(dep["anchor"]) or any(o.kinds.get(s) != "spell" for s in dep["spells"]):
                err("spell_dependency")

        # Ability scores: generation, background increases.
        base = v["base_scores"]
        scores = dict(base["scores"])
        if base["method"] == "standard_array" and sorted(scores.values()) != [8, 10, 12, 13, 14, 15]:
            err("base_scores_invalid")
        elif base["method"] == "point_cost":
            if any(s not in self.costs for s in scores.values()):
                err("base_scores_invalid")
            elif sum(self.costs[s] for s in scores.values()) > 27:
                err("point_cost_exceeded")
        elif base["method"] == "rolled" and not all(3 <= s <= 18 for s in scores.values()):
            err("base_scores_invalid")
        inc = v["background"]["increases"]
        allowed = o.one(bg, "ability_scores", "ability_increase_choice")["abilities"]
        if set(inc) - set(allowed):
            err("background_increase_off_list")
        if sorted(inc.values()) not in ([1, 2], [1, 1, 1]):
            err("background_increase_pattern")
        for a, n in inc.items():
            scores[a] += n
            if scores[a] > 20:
                err("ability_cap")

        # Feats held at level 1.
        bg_feat = o.one(bg, "feat", "feat_grant")["feat"]
        feats: list[tuple[str, int]] = [(bg_feat, 1)]
        versatile = v["species"].get("versatile_feat")
        if versatile:
            if o.one(versatile, "category", "feat_prerequisite")["category"] != "origin":
                err("feat_category")
            feats.append((versatile, 1))
        style = v.get("fighting_style")
        if style:
            feature = f"{cls}.fighting_style"
            if not any(f["entitlement_key"] == feature for f in o.entries) or not o.facts(style["key"], None, "fighting_style_feat"):
                err("fighting_style_not_granted")
            elif style["level"] != o.gain_level(feature):
                err("fighting_style_level")
            feats.append((style["key"], style["level"]))

        # Skills.
        held_skills: set[str] = set(o.one(bg, "skill_proficiencies", "skill_proficiency_grant")["skills"])

        def choose(picks: list[str], fact: dict) -> None:
            if len(picks) != len(set(picks)):
                err("skill_choice_duplicate")
            if set(picks) - set(fact["from_skills"]):
                err("skill_choice_off_list")
            if len(picks) != fact["count"]:
                err("skill_choice_count")
            held_skills.update(picks)

        choose(v["skills"]["class"], o.one(cls, "core_traits", "skill_proficiency_choice"))
        if species == "character_origins.human":
            choose(v["skills"].get("skillful", []), o.one(species, "skillful", "skill_proficiency_choice"))
        if species == "character_origins.elf":
            choose([v["species"]["keen_senses"]], o.one(species, "keen_senses", "skill_proficiency_choice"))
        if "feats.skilled" in dict(feats):
            choose(v["skills"].get("skilled", []), o.one("feats.skilled", "skilled", "skill_proficiency_choice"))
        elif v["skills"].get("skilled"):
            err("skill_source_missing")
        expertise_key = f"{cls}.deft_explorer" if cls == "classes.ranger" else f"{cls}.expertise"
        picks = v["skills"].get("expertise") or v["skills"].get("deft_explorer") or []
        if picks and expertise_key not in o.gained(cls, 5):
            err("expertise_not_granted")
        elif picks:
            fact = o.one(expertise_key, None, "expertise_choice")
            if len(picks) != fact["count_per_gain"] or len(set(picks)) != len(picks):
                err("expertise_count")
            if set(picks) - held_skills:
                err("expertise_not_proficient")

        # Training.
        armor_grant = o.one(cls, "core_traits", "armor_training_grant")
        weapon_grant = o.one(cls, "core_traits", "weapon_proficiency_grant")

        def proficient(weapon: str) -> bool:
            cat = o.one(weapon, None, "weapon_category")["category"]
            props = {f["weapon_property"] for f in o.facts(weapon, None, "weapon_property")}
            return cat in weapon_grant["categories"] or any(
                q["category"] == cat and props & set(q["with_any_property"]) for q in weapon_grant.get("qualified") or [])

        if v["shield"] and not armor_grant["shields"]:
            err("shield_untrained")
        armor = v.get("armor")
        armor_fact = o.one(armor, None, "armor_class_formula") if armor else None
        if armor_fact and armor_fact["category"] not in armor_grant["armor"]:
            err("armor_untrained")

        # Equipment and gold (prose in C27; parsed from the anchored lines).
        cls_text = package_text(self.opts["class_equipment"][cls]["anchor"], v["class_equipment"])
        bg_row = next(b for b in self.opts["backgrounds"] if b["key"] == bg)
        bg_text = package_text(bg_row["equipment_anchor"], v["background"]["equipment"])
        both = (cls_text + " " + bg_text).lower()
        for key in [*v["items"], *([armor] if armor else []), *(["shield"] if v["shield"] else [])]:
            if key.rsplit(".", 1)[-1].replace("_", " ") not in both:
                err(f"item_not_in_package:{key}")
        gold = package_gold(cls_text) + package_gold(bg_text)

        # Level by level.
        die = int(o.one(cls, "core_traits", "hit_point_die")["die"][1:])
        hp_rules = o.facts("character_creation.create_your_character", "hit_points", "class_hit_points") + o.facts(
            "character_creation.level_advancement", "hit_points_and_hit_point_dice", "class_hit_points")
        hp_first = next(f["base"] for f in hp_rules if f["class_key"] == cls and f["when"] == "level_1")
        hp_fixed = next(f["base"] for f in hp_rules if f["class_key"] == cls and f["when"] == "level_gained_fixed")
        toughness = o.facts(species, "dwarven_toughness", "hit_point_maximum_increase") if species == "character_origins.dwarf" else []
        mastery_comp = (f"{cls}.weapon_mastery", "weapon_mastery")
        mastery_rule = o.one(*mastery_comp, "weapon_mastery_choice") if mastery_comp in o.comps else None
        subclass_at = o.gain_level(f"{cls}.{cls.split('.')[1]}_subclass")
        subclass = None
        masteries: list[str] = []
        hp = 0
        expected: dict[str, object] = {}
        listed: dict[str, dict[str, int]] = {k: {} for k in ("attack", "check", "initiative", "save", "armor_class")}
        species_traits = {f"{species}/{c['semantic_key']}" for c in o.by_record.get(species, [])}
        gate: dict[str, str] = {}
        for lv in v["levels"]:
            L = lv["level"]
            if lv["xp"] < self.xp[L]:
                err("xp_below_threshold")
            con_before = mod(scores["constitution"])
            # Hit Points (step 2), with the modifier at the gain.
            method = lv["hp"]["method"]
            if L == 1:
                assert method == "level_1"
                gain = hp_first + con_before
            elif method == "fixed":
                gain = max(1, hp_fixed + con_before)
            else:
                roll = lv["hp"]["roll"]
                if not 1 <= roll <= die:
                    err("hp_roll_range")
                gain = max(1, roll + con_before)
            # Dwarven Toughness: +1 once at creation, +1 per level gained after.
            gain += sum(f["amount"] for f in toughness if f["per"] == ("once" if L == 1 else "level_gained"))
            hp += gain
            # Choices (step 3).
            if lv.get("subclass"):
                if L != subclass_at:
                    err("subclass_level")
                subclass = lv["subclass"]
            elif L == subclass_at and not subclass:
                err("subclass_missing")
            if lv.get("primal_knowledge"):
                pk = lv["primal_knowledge"]
                if pk in held_skills or pk not in o.one(cls, "core_traits", "skill_proficiency_choice")["from_skills"]:
                    err("primal_knowledge_pick")
                held_skills.add(pk)
            feat = lv.get("feat")
            if feat:
                pre = o.one(feat["key"], "category", "feat_prerequisite")
                if pre["category"] != "general" or (pre["minimum_character_level"] or 0) > L:
                    err("feat_category")
                need = pre["minimum_ability_score"]
                if need and not any(scores[a] >= need["score"] for a in need["any_of"]):
                    err("feat_prerequisite")
                rule = o.facts(feat["key"], None, "ability_increase_choice")[0]
                amounts = sorted(feat["increases"].values(), reverse=True)
                if amounts not in rule["patterns"] or (not rule["any_ability"] and set(feat["increases"]) - set(rule["abilities"])):
                    err("feat_increase_pattern")
                for a, n in feat["increases"].items():
                    scores[a] += n
                    if scores[a] > rule["maximum_score"]:
                        err("ability_cap")
                feats.append((feat["key"], L))
            # Step 5: a Constitution modifier rise adds 1 per level attained.
            hp += (mod(scores["constitution"]) - con_before) * L
            # Feat duplicates.
            seen = [k for k, at in feats if at <= L]
            for k in set(seen):
                repeatable = (k, "repeatable") in o.comps or any(f.get("repeatable") for f in o.facts(k, None, "ability_increase_choice"))
                if seen.count(k) > 1 and not repeatable:
                    err("feat_duplicate_nonrepeatable")
            # Masteries.
            masteries += lv.get("masteries", []) + lv.get("add_masteries", [])
            if masteries and not mastery_rule:
                err("mastery_not_granted")
            if mastery_rule:
                by = {r["level"]: r["count"] for r in mastery_rule.get("count_by_level") or []}
                count = by.get(L, mastery_rule["kinds_of_weapons"])
                if len(set(masteries)) != len(masteries):
                    err("mastery_duplicate")
                if len(masteries) != count:
                    err("mastery_count")
                for w in masteries:
                    if mastery_rule.get("melee_only") and o.one(w, None, "weapon_range_class")["range_class"] != "melee":
                        err("mastery_not_melee")
                    if mastery_rule.get("requires_weapon_proficiency") and not proficient(w):
                        err("mastery_not_proficient")
            # Held features and derived values at L.
            held = o.gained(cls, L) | (o.gained(subclass, L) | {subclass} if subclass else set())
            feat_keys = {k for k, at in feats if at <= L}
            dex = mod(scores["dexterity"])
            if armor_fact:
                cap = armor_fact.get("dexterity_maximum")
                ac = armor_fact["base"] + (min(dex, cap) if cap is not None else dex) * armor_fact["adds_dexterity_modifier"]
                if "feats.defense" in feat_keys:
                    d = o.one("feats.defense", "defense", "armored_armor_class_bonus")
                    ac += d["bonus"] if armor_fact["category"] in d["while_wearing"] else 0
            elif v["base_ac"] == "unarmored_defense":
                ud = o.one(f"{cls}.unarmored_defense", "unarmored_defense", "unarmored_armor_class")
                if v["shield"] and not ud["shield_allowed"]:
                    err("unarmored_defense_shield")
                ac = ud["base"] + sum(mod(scores[a]) for a in ud["adds_modifiers"])
            else:
                ac = 10 + dex
            if v["shield"] and armor_grant["shields"]:
                ac += o.one("equipment.armor.shield", "shield", "shield_bonus")["bonus"]
            grants = [f for f in o.facts(species, "speed", "speed_grant") if f["mode"] == "walk"]
            for c_key, option in v["species"].get("choices", {}).items():
                grants += [f for f in o.facts(species, c_key, "speed_grant")
                           if f["chosen"] and f["chosen"]["option"] == option]
            speed = grants[-1]["feet"]  # a chosen lineage's Speed replaces the base
            if armor_fact and armor_fact.get("strength_minimum") and scores["strength"] < armor_fact["strength_minimum"]:
                speed -= HEAVY_ARMOR_SPEED_PENALTY
            for feature in sorted(held):
                for f in o.facts(feature, None, "speed_increase"):
                    worn = armor_fact["category"] if armor_fact else None
                    if worn in (f.get("not_wearing") or []) or (f.get("not_wielding_shield") and v["shield"]):
                        continue
                    bonus = {r["level"]: r["bonus"] for r in f.get("feet_by_level") or []}
                    speed += f.get("feet") or bonus[L]
            got: dict[str, object] = {"hp_max": hp, "ac": ac, "speed_walk": speed, "pb": self.pb(L),
                                      "mastery_count": len(masteries), "scores": dict(scores)}
            for res in ("rages", "second_wind", "action_surge", "focus_points", "channel_divinity", "favored_enemy"):
                q = o.quantity(cls, res, L)
                if q is not None:
                    got[f"res.{res}"] = q
            slots = sorted((f["slot_level"], f["slots"]) for f in o.facts(cls, "progression", "spell_slot_progression")
                           if f["character_level"] == L)
            if slots:
                got["slots"] = [n for _, n in slots]
            if L == 1:
                got["saves"] = sorted(o.one(*core, "saving_throw_proficiency_grant")["abilities"])
                got["skills"] = sorted(held_skills)
                got["gp"] = gold
                res_facts = [f for c_key, option in v["species"].get("choices", {}).items()
                             for f in o.facts(species, None, "damage_response_grant")
                             if f["chosen"] and f["chosen"]["choice"]["component_key"] == c_key and f["chosen"]["option"] == option]
                res_facts += [f for f in o.facts(species, None, "damage_response_grant") if not f["chosen"]]
                got["resistances"] = sorted(f["damage_type"] for f in res_facts)
                got["weapons"] = sorted(weapon_grant["categories"] + [
                    w for w in self.opts["weapons"] if w.startswith("equipment.") and proficient(w)
                    and o.one(w, None, "weapon_category")["category"] not in weapon_grant["categories"]])
                got["armor_training"] = sorted(armor_grant["armor"] + (["shield"] if armor_grant["shields"] else []))
                fixed = [t["record_key"] for rec, comp in (core, (bg, "tool_proficiency"))
                         for f in o.facts(rec, comp, "tool_proficiency_grant") for t in f["tools"]]
                chosen = []
                for rec, comp, pick in ((bg, "tool_proficiency", v["background"].get("tool_choice")),
                                        (*core, v.get("class_tool_choice"))):
                    for f in o.facts(rec, comp, "tool_proficiency_choice"):
                        records = {op["tool_variants_of"]["record_key"] for op in f["options"] if op["tool_variants_of"]}
                        if not pick or pick["record"] not in records:
                            err("tool_choice")
                        else:
                            chosen.append(f"{pick['record']}:{pick['variant']}")
                got["tools"] = sorted(set(fixed + chosen))
            for field, want in lv["expect"].items():
                expected[f"{v['id']}.L{L}.{field}"] = want
                if got.get(field) != want:
                    err(f"expect:{field}")
            # Today: the advancement table and contributor listings.
            keys = held | feat_keys | {species} | species_traits
            for table in listed:
                for k in sorted(keys & self.rt[table]):
                    listed[table].setdefault(k, L)
            if L > 1:
                grants_at = self.rt["species_grants"].get(species)
                ok = ((cls, L) in self.rt["reviewed_levels"] and grants_at is not None and L not in grants_at
                      and (not lv.get("subclass") or lv["subclass"] in self.rt["reviewed_subclasses"].get((cls, L), set())))
                gate[str(L)] = "table_admits" if ok else "table_refuses"
        today = v["today"]
        if today["gate"] != gate:
            err("today:gate")
        if today["listed"] != listed:
            err("today:listed")
        for k, entry in today["executed_despite_listing"].items():
            # A plain anchor, or a scoped entry: its anchor, a stated scope and anchored evidence.
            if isinstance(entry, dict):
                ok = (anchor_ok(entry["anchor"]) and bool(entry.get("scope"))
                      and bool(entry.get("evidence")) and all(anchor_ok(e) for e in entry["evidence"]))
            else:
                ok = anchor_ok(entry)
            if not ok or not any(k in t for t in listed.values()):
                err("today:executed")
        self.expected = expected
        self.derived = {"gate": gate, "listed": listed}
        return codes


def patched(base: dict, patch: list) -> dict:
    v = copy.deepcopy(base)
    for path, value in patch:
        node = v
        for p in path[:-1]:
            node = node[p]
        node[path[-1]] = value
    return v


CITE = r"[\w./-]+\.(?:md|py):\d+(?:#[^;)\"`]+)?"  # a file:line citation and its phrase, in any text


def check_options(o: Oracle, opts: dict, runtime: dict) -> tuple[list[str], str]:
    """Every claim options.json makes, against the oracle, the SRD and the code vocabularies."""
    text = json.dumps(opts)
    anchors = re.findall(CITE, text)
    bad = [f"anchor:{a}" for a in anchors if not anchor_ok(a)]
    triples = re.findall(r'\["([\w.]+)", "(\w+)", "(typed|prose)"(?:, "(\w+)")?\]', text)
    for rec, comp, claim, status in triples:
        c = o.comps.get((rec, comp))
        if c is None or claim != ("typed" if o.typed(c) else "prose") or (status and status not in opts["statuses"]):
            bad.append(f"c27:{rec}/{comp}={claim}")
    listed_comps = {(r, c) for r, c, _, _ in triples}
    for row in opts["species"] + opts["backgrounds"]:  # every component is accounted for
        missing = {(row["key"], c["semantic_key"]) for c in o.by_record[row["key"]]} - listed_comps
        bad += [f"unlisted:{r}/{c}" for r, c in sorted(missing)]
    for row in opts["species"]:
        for c_key, enum in row.get("variants", {}).items():
            typed = {f["chosen"]["option"] for f in o.facts(row["key"])
                     if f.get("chosen") and f["chosen"]["choice"]["component_key"] == c_key}
            if enum not in ENUMS or typed - ENUMS[enum]:
                bad.append(f"variants:{row['key']}/{c_key}")
        spells = row.get("spells", {})
        for key in [*spells.get("always", []), *(s for group in spells.get("by_lineage", {}).values() for s in group)]:
            if o.kinds.get(key) != "spell":
                bad.append(f"spell:{key}")
        if "by_lineage" in spells and set(spells["by_lineage"]) != ENUMS.get(next(iter(row["variants"].values()))):
            bad.append(f"lineages:{row['key']}")
    for key, (cat, rng, mastery) in ((k, w) for k, w in opts["weapons"].items() if k != "note"):
        if key not in o.by_record:
            bad.append(f"weapon:{key}")
            continue
        got = (o.one(key, None, "weapon_category")["category"], o.one(key, None, "weapon_range_class")["range_class"],
               o.one(key, None, "weapon_mastery")["mastery"])
        if got != (cat, rng, mastery):
            bad.append(f"weapon:{key}")
    for key, (cat, base, dex_max, str_min) in ((k, a) for k, a in opts["armor"].items() if k != "note"):
        f = o.one(key, None, "armor_class_formula")
        if (f["category"], f["base"], f.get("dexterity_maximum"), f.get("strength_minimum")) != (cat, base, dex_max, str_min):
            bad.append(f"armor:{key}")
    all_weapons = {k for (k, _), c in o.comps.items() if any(f["family"] == "weapon_category" for f in c["facts"])}
    all_armor = {k for (k, _), c in o.comps.items() if any(f["family"] == "armor_class_formula" for f in c["facts"])}
    if all_weapons != set(opts["weapons"]) - {"note"} or all_armor != set(opts["armor"]) - {"note"}:
        bad.append("equipment_maps_incomplete")
    keys = [r["key"] for r in opts["backgrounds"] + opts["species"] + opts["origin_feats"] + opts["general_feats_l4"]]
    keys += list(opts["subclasses_l3"].values())
    bad += [f"record:{k}" for k in keys if k not in o.kinds]
    # Section semantics beyond citations and claims.
    grants = runtime["species_grants"]
    for row in opts["species"]:
        if {int(k) for k in row.get("level_grants", {})} != set(grants.get(row["key"], ())):
            bad.append(f"level_grants:{row['key']}")
    classes = set(opts["subclasses_l3"])
    if {k for k in opts["class_equipment"] if k.startswith("classes.")} != classes:
        bad.append("class_equipment_classes")
    rules = opts["mastery_rules"]
    claimed = {c for c in rules if any(e[1] == "weapon_mastery" for e in rules[c]["c27"])}
    if set(rules) != classes or claimed != {c for c in classes if (f"{c}.weapon_mastery", "weapon_mastery") in o.comps}:
        bad.append("mastery_rules_classes")
    styles = {r for r, _, _, _ in re.findall(r'\["([\w.]+)", "(\w+)", "(typed|prose)"(?:, "(\w+)")?\]',
                                               json.dumps(opts["fighting_styles"])) if r.startswith("feats.")}
    if styles != {k for (k, _), c in o.comps.items() if any(f["family"] == "fighting_style_feat" for f in c["facts"])}:
        bad.append("fighting_style_feats")
    summary = (f"{len(anchors)} citations, {len(triples)} c27 claims, {len(keys)} records, "
               f"{len(all_weapons)} weapons, {len(all_armor)} armors")
    return bad, summary


def _set(path: list, value: object):  # noqa: ANN202 - mutation helper
    return lambda m: patched_into(m, path, value)


def patched_into(m: dict, path: list, value: object) -> None:
    node = m
    for p in path[:-1]:
        node = node[p]
    if value is DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value


DELETE = object()
#: name -> (mutation of options.json, the failure prefix that must catch it, alone).
OPTION_MUTATIONS = {
    "weapon_mastery_drift": (_set(["weapons", "equipment.weapons.longsword", 2], "vex"), "weapon:"),
    "weapon_unknown_key": (_set(["weapons", "equipment.weapons.katana"], ["martial", "melee", "sap"]),
                           ("weapon:", "equipment_maps_incomplete")),
    "weapon_dropped": (_set(["weapons", "equipment.weapons.blowgun"], DELETE), "equipment_maps_incomplete"),
    "armor_strength_drift": (_set(["armor", "equipment.armor.chain_mail", 3], 15), "armor:"),
    "c27_claim_flipped": (_set(["tools", "c27", 0, 2], "prose"), "c27:"),
    "status_unknown": (_set(["tools", "c27", 0, 3], "maybe"), "c27:"),
    "component_unlisted": (lambda m: m["species"][0]["c27"].pop(0), "unlisted:"),
    "variant_enum_wrong": (lambda m: [r["variants"].update({k: "GnomishLineage" for k in r["variants"]})
                                      for r in m["species"] if r["key"] == "character_origins.elf"],
                           ("variants:", "lineages:")),  # the lineage spell keys follow the enum
    "spell_not_spell": (lambda m: [r["spells"]["always"].append("feats.alert")
                                   for r in m["species"] if r["key"] == "character_origins.tiefling"], "spell:"),
    "lineage_dropped": (lambda m: [r["spells"]["by_lineage"].pop("drow")
                                   for r in m["species"] if r["key"] == "character_origins.elf"], "lineages:"),
    "level_grant_dropped": (lambda m: [r["level_grants"].pop("3")
                                       for r in m["species"] if r["key"] == "character_origins.elf"], "level_grants:"),
    "class_equipment_dropped": (_set(["class_equipment", "classes.monk"], DELETE), "class_equipment_classes"),
    "mastery_rule_claimed": (_set(["mastery_rules", "classes.monk", "c27"],
                                  [["classes.fighter.weapon_mastery", "weapon_mastery", "typed", "exact"]]),
                             "mastery_rules_classes"),
    "style_feat_dropped": (lambda m: m["fighting_styles"]["c27"].pop(0), "fighting_style_feats"),
    "record_typo": (_set(["subclasses_l3", "classes.rogue"], "classes.rogue.theif"), "record:"),
    "anchor_phrase_drift": (lambda m: m["class_equipment"]["classes.barbarian"].update(
        anchor=m["class_equipment"]["classes.barbarian"]["anchor"].replace("Greataxe", "Greatclub")), "anchor:"),
}


def main() -> int:
    failures: list[str] = []
    o = Oracle(ORACLE)
    if o.sha != ORACLE_SHA or o.schema != SCHEMA:
        print(f"FAIL oracle pin: {o.sha} {o.schema}")
        return 1
    print(f"oracle C27 sha256 {o.sha[:16]}... {o.schema}: pinned")
    opts = json.loads((HERE / "options.json").read_text(encoding="utf-8"))
    vecs = json.loads((HERE / "vectors.json").read_text(encoding="utf-8"))["vectors"]
    ctls = json.loads((HERE / "invalid.json").read_text(encoding="utf-8"))["controls"]

    runtime = runtime_tables()
    bad, summary = check_options(o, opts, runtime)
    print(f"options: {summary}: {'OK' if not bad else bad}")
    failures += bad
    # Drift detection: each mutation of options.json must be caught by the check it names.
    missed = []
    for name, (mutate, prefix) in OPTION_MUTATIONS.items():
        m = copy.deepcopy(opts)
        mutate(m)
        got = [g for g in check_options(o, m, runtime)[0] if g not in bad]  # what the mutation adds
        if not got or not all(g.startswith(prefix) for g in got):
            missed.append(f"{name}:{got}")
    print(f"options mutations: {len(OPTION_MUTATIONS) - len(missed)}/{len(OPTION_MUTATIONS)} caught"
          + (f" MISSED {missed}" if missed else ""))
    failures += [f"mutation:{m}" for m in missed]
    for name in ("equipment.md:455#by 10 feet", "character-creation.md:810#for each level you have attained"):
        if not anchor_ok(name):
            failures.append(f"anchor:{name}")
    # Every file:line citation in vectors.json, prose included, carries a phrase found on that line.
    vtext = (HERE / "vectors.json").read_text(encoding="utf-8") + (HERE / "README.md").read_text(encoding="utf-8")
    cites = re.findall(CITE, vtext)
    bad_cites = [a for a in cites if not anchor_ok(a)]
    print(f"vectors.json + README.md: {len(cites)} citations: {'OK' if not bad_cites else bad_cites}")
    failures += [f"cite:{a}" for a in bad_cites]

    check = Check(o, opts, runtime)
    proof: dict[str, object] = {}
    by_id = {}
    for v in vecs:
        by_id[v["id"]] = v
        codes = check.run(v)
        dup = set(proof) & set(check.expected)
        proof |= check.expected
        status = "OK" if not codes and not dup else f"FAIL {sorted(set(codes))} {sorted(dup)}"
        print(f"vector {v['id']}: {status}")
        if codes or dup:
            failures.append(v["id"])
            print("   derived today:", json.dumps(check.derived))
    for c in ctls:
        codes = set(check.run(patched(by_id[c["base"]], c["patch"])))
        want = set(c["codes"])
        is_claim = lambda x: x.startswith(("expect:", "today:"))  # noqa: E731
        claim = all(is_claim(w) for w in want)
        seen = codes if claim else {x for x in codes if not is_claim(x)}
        ok = seen == want and anchor_ok(c["rule"])
        print(f"control {c['id']}: {'OK' if ok else 'FAIL'} {sorted(seen)}")
        if not ok:
            failures.append(c["id"])
    alts = json.loads((HERE / "invalid.json").read_text(encoding="utf-8"))["alternatives"]
    for a in alts:
        rule = sorted({x for x in check.run(patched(by_id[a["base"]], a["patch"]))
                       if not x.startswith(("expect:", "today:"))})
        print(f"alternative {a['id']}: {'OK' if not rule else f'FAIL {rule}'}")
        if rule:
            failures.append(a["id"])
    digest = hashlib.sha256(json.dumps(proof, sort_keys=True).encode()).hexdigest()
    print(f"proof keys: {len(proof)} unique, sha256 {digest[:16]}...")
    print("RESULT:", "PASS" if not failures else f"FAIL {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
