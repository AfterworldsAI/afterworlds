"""CRD Issue 15d (#231 M2) -- independent delta check of the native C28 preview.

REVIEW MATERIAL ONLY. Standard library only: it imports no project code and
reads nothing of ``build_c28_preview.py`` or the candidate. It reads:

* the recorded C27 successor (committed);
* the preview oracle (git-ignored ``preview/``);
* the SRD Markdown, whose C28 entries it parses again itself, by heading,
  sentence and (for the Monk and Rogue columns) table.

    python review-15d-m2/native-c28/delta_check.py [--base B] [--preview P]
        [--report R]

It asserts that the preview is recorded C27 plus exactly the facts ``printed``
re-parses, and what necessarily moves with them: handling prose_bound -> mixed
or facts added beside a mixed component's own, the accepted irreducibility
reason kept, one contextual claim per fact and bound span, one expected rule
per component, family and span set, obligations gaining exactly the families,
the 39 -> 40 lift, and SIMULATED evidence only on the batches the changed
components are bound in. Fact qualifiers (``printed_qualifiers``) likewise:
exactly the printed ones, each naming a fact the component holds by its content
key, with a contextual claim on a bound span and no expected rule; a component
gaining only qualifiers keeps its facts, handling and applicability. Every
other fact, component and collection is unchanged, and so is each component a
C28 fact names. Writes the report (write-once: an existing report must be
reproduced byte for byte).

``printed`` covers the entries listed in ``ENTRIES`` and ``QUALIFIERS``. A
candidate fact or qualifier not listed there makes the check fail: extend them
from the SRD, never from the candidate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
C27 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
PREVIEW = HERE / "preview/srd-5-2-1-corpus-8781d4e0-a3b-c28-PREVIEW.json"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
REPORT = HERE / "reports/c28-delta.json"
OLD = {
    "version": "5d-representation-schema-39",
    "hash": "439ea11180c3d63339a87cb67236e763e1d623749315a20883a1aa5854e70171",  # pragma: allowlist secret  # noqa: E501
}
NEW = {
    "version": "5d-representation-schema-40",
    "hash": "c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd",  # pragma: allowlist secret  # noqa: E501
}
LIFT, PRIOR_LIFT = "5d-lift-schema-39-to-40", "5d-lift-schema-38-to-39"
#: Fields a re-issued acceptance row of a touched batch may differ in.
EVIDENCE = {
    "batches": {"rule", "proposal_identity"},
    "records": {"reviewer", "accepted_at"},
    "review_unit_records": {"reviewer", "accepted_at"},
    "schema_anchors": {"proposal_identity", "schema_version", "schema_hash"},
}
#: Payload fields naming a record rather than a component.
RECORD_FIELDS = {
    "grants",
    "excluding",
    "plus_class_level",
    "class_record_key",
    "reduction_plus_class_level",
}

# ---------------------------------------------------------------------------
# Reading the SRD
# ---------------------------------------------------------------------------

_FILES: dict[str, list[str]] = {}


def lines(file: str) -> list[str]:
    if file not in _FILES:
        _FILES[file] = (SRC / file).read_text(encoding="utf-8").splitlines()
    return _FILES[file]


def section(file: str, *heads: str) -> list[str]:
    """The lines under the last of *heads*, each found (as a heading line
    starting with it) after the one before, up to the next heading of the same
    or a higher level."""
    text, at = lines(file), 0
    for h in heads:
        hits = [i for i in range(at, len(text)) if text[i].startswith(h)]
        assert hits, (file, h)
        at = hits[0] + 1
    level = len(heads[-1]) - len(heads[-1].lstrip("#"))
    out = []
    for line in text[at:]:
        mark = len(line) - len(line.lstrip("#"))
        if line.startswith("#") and mark <= level:
            break
        out.append(line)
    return out


def one(pattern: str, body: list[str]) -> tuple[str, ...]:
    """The groups of the one match of *pattern* in the section."""
    found = [m for line in body for m in re.finditer(pattern, line)]
    assert len(found) == 1, (pattern, len(found))
    return found[0].groups()


def column(file: str, title: str, name: str) -> list[tuple[int, str]]:
    """(level, cell) of the named column of the ``**title**`` HTML table."""
    text = lines(file)
    (start,) = [i for i, x in enumerate(text) if x.strip() == f"**{title}**"]
    end = next(i for i in range(start, len(text)) if text[i].strip() == "</table>")
    body = "\n".join(text[start:end])
    heads = re.findall(r"<th>(.*?)</th>", body)
    rows = re.findall(r"<tr>(.*?)</tr>", body, flags=re.S)
    out = []
    for r in rows:
        cells = re.findall(r"<td>(.*?)</td>", r)
        if cells:
            out.append((int(cells[0]), cells[heads.index(name)]))
    assert [lv for lv, _ in out] == list(range(1, 21)), title
    return out


WORD = {"one": 1, "a": 1, "two": 2, "twice": 2, "once": 1}
REST = {"Short": "short_rest", "Long": "long_rest"}


def ref(record: str, comp: str) -> dict[str, str]:
    return {"component_key": comp, "record_key": record}


def dice(count: str, die: str, modifier: int = 0) -> dict[str, Any]:
    return {"count": int(count), "die": die, "modifier": modifier}


def economy(cost: str) -> dict[str, Any]:
    return {
        "cost": {"Bonus Action": "bonus_action", "Reaction": "reaction"}[cost],
        "family": "action_economy",
    }


def uses(record: str, key: str, regain: list[tuple[str, str]]) -> dict[str, Any]:
    """``feature_uses`` counted by the class's progression; *regain* is
    (rest, "one"|"all") as printed."""
    return {
        "count_from": ref(record, "progression"),
        "entitlement_key": key,
        "expended_per_use": 1,
        "family": "feature_uses",
        "regain": [
            {
                "all_uses": n == "all",
                "on": REST[r],
                "uses": None if n == "all" else WORD[n],
            }
            for r, n in regain
        ],
    }


def save_dc(base: str, ability: str) -> dict[str, Any]:
    return {
        "ability": ability.lower(),
        "base": int(base),
        "plus_proficiency_bonus": True,
    }


Entry = tuple[str, str, Callable[[], list[dict[str, Any]]]]
ENTRIES: list[Entry] = []


def entry(
    record: str, comp: str
) -> Callable[[Callable[[], list[dict[str, Any]]]], Any]:
    def add(fn: Callable[[], list[dict[str, Any]]]) -> Any:
        ENTRIES.append((record, comp, fn))
        return fn

    return add


# --- Extra Attack (five classes) -------------------------------------------


def _extra_attack(cls: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        n, once = one(
            r"^You can attack (twice) instead of (once) whenever you take the Attack "
            r"action on your turn\.$",
            section("classes.md", f"## {cls}", "#### Level 5: Extra Attack"),
        )
        assert WORD[once] == 1
        return [
            {
                "activity": "attack_roll",
                "cost": None,
                "count": WORD[n],
                "family": "action_allowance",
                "instead_of": ref("glossary.attack", "attack_roll"),
                "per": "attack_action_on_own_turn",
            }
        ]

    return fn


for _cls in ("Barbarian", "Fighter", "Monk", "Paladin", "Ranger"):
    ENTRIES.append(
        (f"classes.{_cls.lower()}.extra_attack", "extra_attack", _extra_attack(_cls))
    )


# --- Rogue -------------------------------------------------------------------


@entry("classes.rogue.sneak_attack", "sneak_attack")
def _sneak() -> list[dict[str, Any]]:
    body = section("classes.md", "## Rogue", "#### Level 1: Sneak Attack")
    die, adv, prop, rng = one(
        r"Once per turn, you can deal an extra 1(d\d+) damage to one creature you hit "
        r"with an attack roll if you have (Advantage) on the roll and the attack uses "
        r"a (Finesse) or a (Ranged) weapon\. The extra damage's type is the same as "
        r"the weapon's type\.",
        body,
    )
    feet, cond = one(
        r"^You don't need Advantage on the attack roll if at least one of your allies "
        r"is within (\d+) feet of the target, the ally doesn't have the (\w+) "
        r"condition, and you don't have Disadvantage on the attack roll\. The extra "
        r"damage increases as you gain Rogue levels, as shown in the Sneak Attack "
        r"column of the Rogue Features table\.$",
        body,
    )
    counts = []
    for level, cell in column("classes.md", "Rogue Features", "Sneak Attack"):
        n, d = re.fullmatch(r"(\d+)(d\d+)", cell).groups()  # type: ignore[union-attr]
        assert d == die, cell
        counts.append({"count": int(n), "level": level})
    return [
        {
            "ally_arm_requires_no_disadvantage": True,
            "ally_not": cond.lower(),
            "ally_within_ft_of_target": int(feet),
            "count_by_level": counts,
            "damage_type_of_weapon": True,
            "die": die,
            "family": "extra_damage_dice",
            "once_per_turn": True,
            "optional": True,
            "weapon_properties": [prop.lower()],
            "weapon_range_classes": [rng.lower()],
            "with_advantage": adv == "Advantage",
        }
    ]


@entry("classes.rogue.cunning_action", "cunning_action")
def _cunning_action() -> list[dict[str, Any]]:
    acts = one(
        r"^Your quick thinking and agility allow you to move and act quickly\. On "
        r"your turn, you can take one of the following actions as a Bonus Action: "
        r"(\w+), (\w+), or (\w+)\.$",
        section("classes.md", "## Rogue", "#### Level 2: Cunning Action"),
    )
    return [
        {
            "family": "bonus_action_grant",
            "grants": sorted(f"glossary.{a.lower()}" for a in acts),
            "while_gate": None,
        }
    ]


@entry("classes.rogue.steady_aim", "steady_aim")
def _steady_aim() -> list[dict[str, Any]]:
    cost, speed = one(
        r"^As a (Bonus Action), you give yourself Advantage on your next attack roll "
        r"on the current turn\. You can use this feature only if you haven't moved "
        r"during this turn, and after you use it, your Speed is (\d+) until the end "
        r"of the current turn\.$",
        section("classes.md", "## Rogue", "#### Level 3: Steady Aim"),
    )
    return [
        economy(cost),
        {
            "family": "advantage",
            "roll": {"ability": None, "actor": "subject", "context": "attack_roll"},
            "state": "advantage",
            "use_limit": "next_qualifying_roll",
        },
        {"family": "unmoved_this_turn_requirement", "requires_not_moved": True},
        {
            "can_increase": True,
            "change": "set_to",
            "family": "speed_modification",
            "feet": int(speed),
            "mode": None,
        },
        {"family": "effect_duration", "until": "end_of_turn", "whose": "subject"},
    ]


@entry("classes.rogue.uncanny_dodge", "uncanny_dodge")
def _uncanny() -> list[dict[str, Any]]:
    (cost,) = one(
        r"^When an attacker that you can see hits you with an attack roll, you can "
        r"take a (Reaction) to halve the attack's damage against you \(round down\)\.$",
        section("classes.md", "## Rogue", "#### Level 5: Uncanny Dodge"),
    )
    return [
        economy(cost),
        {
            "damage_includes_any_of": [],
            "family": "hit_damage_reduction_reaction",
            "halved_round_down": True,
            "redirect": None,
            "reduces_total_damage": False,
            "reduction_dice": None,
            "reduction_plus_ability": None,
            "reduction_plus_class_level": None,
            "requires_seeing_attacker": True,
        },
    ]


@entry("classes.rogue.cunning_strike", "cunning_strike")
def _cunning_strike() -> list[dict[str, Any]]:
    base, ab = one(
        r"^If a Cunning Strike effect requires a saving throw, the DC equals (\d+) "
        r"plus your (\w+) modifier and Proficiency Bonus\.$",
        section("classes.md", "## Rogue", "#### Level 5: Cunning Strike"),
    )
    return [{"dc": save_dc(base, ab), "family": "feature_save_dc"}]


@entry("classes.rogue.thief.fast_hands", "use_an_object")
def _fast_hands() -> list[dict[str, Any]]:
    (act,) = one(
        r"^_Use an Object\._ Take the (\w+) action, or take the Magic action to use a "
        r"magic item that requires that action\.$",
        section("classes.md", "### Rogue Subclass: Thief", "#### Level 3: Fast Hands"),
    )
    return [
        {
            "family": "bonus_action_grant",
            "grants": [f"glossary.{act.lower()}"],
            "while_gate": None,
        }
    ]


@entry("classes.rogue.thief.second_story_work", "jumper")
def _jumper() -> list[dict[str, Any]]:
    to, frm = one(
        r"^_Jumper\._ You can determine your jump distance using your (\w+) rather "
        r"than your (\w+)\.$",
        section(
            "classes.md", "### Rogue Subclass: Thief", "#### Level 3: Second-Story Work"
        ),
    )
    return [
        {
            "family": "ability_substitution",
            "from_ability": frm.lower(),
            "optional": True,
            "rolls": ["jump_distance"],
            "to_ability": to.lower(),
            "while_gate": None,
        }
    ]


# --- Monk --------------------------------------------------------------------

MARTIAL_ARTS = ref("classes.monk.martial_arts", "martial_arts")


def _martial_arts() -> list[str]:
    return section("classes.md", "## Monk", "#### Level 1: Martial Arts")


@entry("classes.monk.martial_arts", "martial_arts")
def _gate() -> list[dict[str, Any]]:
    body = _martial_arts()
    members = [
        {
            "category": m.group(1).lower(),
            "range_class": m.group(2).lower(),
            "requires_property": m.group(3) and m.group(3).lower(),
        }
        for line in body
        if (
            m := re.fullmatch(
                r"- (Simple|Martial) (Melee|Ranged) weapons"
                r"(?: that have the (\w+) property)?",
                line,
            )
        )
    ]
    assert len(members) == 2, members
    one(
        r"^You gain the following benefits while you are unarmed or wielding only "
        r"Monk weapons and you aren't wearing armor or wielding a Shield\.$",
        body,
    )
    return [
        {
            "family": "weapon_set_benefit_gate",
            "members": members,
            "no_armor": True,
            "no_shield": True,
            "unarmed_or_only_set_weapons": True,
        }
    ]


@entry("classes.monk.martial_arts", "bonus_unarmed_strike")
def _bonus_strike() -> list[dict[str, Any]]:
    body = _martial_arts()
    one(
        r"^_Bonus Unarmed Strike\._ You can make an Unarmed Strike as a Bonus "
        r"Action\.$",
        body,
    )
    # Codex correction: no Attack action prerequisite is printed.
    assert not any("Attack action" in x for x in body if "Bonus Unarmed" in x)
    return [
        {
            "family": "bonus_action_grant",
            "grants": ["glossary.unarmed_strike"],
            "while_gate": MARTIAL_ARTS,
        }
    ]


@entry("classes.monk.martial_arts", "martial_arts_die")
def _die() -> list[dict[str, Any]]:
    (first,) = one(
        r"^_Martial Arts Die\._ You can roll 1(d\d+) in place of the normal damage of "
        r"your Unarmed Strike or Monk weapons\. This die changes as you gain Monk "
        r"levels, as shown in the Martial Arts column of the Monk Features table\.$",
        _martial_arts(),
    )
    col = []
    for level, cell in column("classes.md", "Monk Features", "Martial Arts"):
        (d,) = re.fullmatch(r"1(d\d+)", cell).groups()  # type: ignore[union-attr]
        col.append({"die": d, "level": level})
    assert col[0]["die"] == first
    return [
        {
            "die_by_level": col,
            "family": "damage_die_option",
            "made_with": ["weapon", "unarmed_strike"],
            "optional": True,
            "while_gate": MARTIAL_ARTS,
        }
    ]


@entry("classes.monk.martial_arts", "dexterous_attacks")
def _dexterous() -> list[dict[str, Any]]:
    to, frm, to2, frm2 = one(
        r"^_Dexterous Attacks\._ You can use your (\w+) modifier instead of your (\w+) "
        r"modifier for the attack and damage rolls of your Unarmed Strikes and Monk "
        r"weapons\. In addition, when you use the Grapple or Shove option of your "
        r"Unarmed Strike, you can use your (\w+) modifier instead of your (\w+) "
        r"modifier to determine the save DC\.$",
        _martial_arts(),
    )
    assert (to, frm) == (to2, frm2)
    return [
        {
            "family": "ability_substitution",
            "from_ability": frm.lower(),
            "optional": True,
            "rolls": ["attack_roll", "damage_roll", "unarmed_strike_save_dc"],
            "to_ability": to.lower(),
            "while_gate": MARTIAL_ARTS,
        }
    ]


FOCUS = ref("classes.monk.monks_focus", "monks_focus")


def _focus() -> list[str]:
    return section("classes.md", "## Monk", "#### Level 2: Monk's Focus")


@entry("classes.monk.monks_focus", "monks_focus")
def _focus_facts() -> list[dict[str, Any]]:
    body = _focus()
    r1, r2 = one(
        r"^When you expend a Focus Point, it is unavailable until you finish a "
        r"(Short) or (Long) Rest, at the end of which you regain all your expended "
        r"points\.$",
        body,
    )
    base, ab = one(
        r"The save DC equals (\d+) plus your (\w+) modifier and Proficiency Bonus\.$",
        body,
    )
    return [
        uses("classes.monk", "focus_points", [(r1, "all"), (r2, "all")]),
        {"dc": save_dc(base, ab), "family": "feature_save_dc"},
    ]


@entry("classes.monk.monks_focus", "flurry_of_blows")
def _flurry() -> list[dict[str, Any]]:
    (n,) = one(
        r"^\*\*_Flurry of Blows\._\*\* You can expend (\d+) Focus Point to make two "
        r"Unarmed Strikes as a Bonus Action\.$",
        _focus(),
    )
    return [{"family": "feature_use_cost", "uses": int(n), "uses_of": FOCUS}]


@entry("classes.monk.uncanny_metabolism", "uncanny_metabolism")
def _metabolism() -> list[dict[str, Any]]:
    body = section("classes.md", "## Monk", "#### Level 2: Uncanny Metabolism")
    one(r"^When you roll Initiative, you can regain all expended Focus Points\.", body)
    (rest,) = one(
        r"^Once you use this feature, you can't use it again until you finish a "
        r"(Long) Rest\.$",
        body,
    )
    # Only the Focus restoration is C28's; the Hit Point regain is not typed.
    return [
        {
            "family": "feature_use_restoration",
            "not_again_until_finishing": REST[rest],
            "on": "rolling_initiative",
            "uses_of": FOCUS,
        }
    ]


@entry("classes.monk.deflect_attacks", "deflect_attacks")
def _deflect() -> list[dict[str, Any]]:
    body = section("classes.md", "## Monk", "#### Level 3: Deflect Attacks")
    t1, t2, t3, cost, n, d, ab = one(
        r"^When an attack roll hits you and its damage includes (\w+), (\w+), or "
        r"(\w+) damage, you can take a (Reaction) to reduce the attack's total damage "
        r"against you\. The reduction equals (\d+)(d\d+) plus your (\w+) modifier and "
        r"Monk level\.$",
        body,
    )
    pts, melee, ranged, save, rolls, plus = one(
        r"^If you reduce the damage to 0, you can expend (\d+) Focus Point to redirect "
        r"some of the attack's force\. If you do so, choose a creature you can see "
        r"within (\d+) feet of yourself if the attack was a melee attack or a creature "
        r"you can see within (\d+) feet of yourself that isn't behind Total Cover if "
        r"the attack was a ranged attack\. That creature must succeed on a (\w+) "
        r"saving throw or take damage equal to (two) rolls of your Martial Arts die "
        r"plus your (\w+) modifier\. The damage is the same type dealt by the "
        r"attack\.$",
        body,
    )
    return [
        economy(cost),
        {
            "damage_includes_any_of": sorted(t.lower() for t in (t1, t2, t3)),
            "family": "hit_damage_reduction_reaction",
            "halved_round_down": False,
            "redirect": {
                "cost": int(pts),
                "cost_uses_of": FOCUS,
                "damage_die_of": ref("classes.monk.martial_arts", "martial_arts_die"),
                "damage_die_rolls": WORD[rolls],
                "damage_plus_ability": plus.lower(),
                "damage_type_of_attack": True,
                "melee_within_ft": int(melee),
                "only_when_reduced_to_zero": True,
                "ranged_target_not_behind_total_cover": True,
                "ranged_within_ft": int(ranged),
                "save_ability": save.lower(),
                "save_dc_of": FOCUS,
                "target_must_be_seen": True,
            },
            "reduces_total_damage": True,
            "reduction_dice": dice(n, d),
            "reduction_plus_ability": ab.lower(),
            "reduction_plus_class_level": "classes.monk",
            "requires_seeing_attacker": False,
        },
    ]


@entry("classes.monk.stunning_strike", "stunning_strike")
def _stunning() -> list[dict[str, Any]]:
    (n,) = one(
        r"^Once per turn when you hit a creature with a Monk weapon or an Unarmed "
        r"Strike, you can expend (\d+) Focus Point to attempt a stunning strike\.",
        section("classes.md", "## Monk", "#### Level 5: Stunning Strike"),
    )
    return [{"family": "feature_use_cost", "uses": int(n), "uses_of": FOCUS}]


# --- Fighter -----------------------------------------------------------------


@entry("classes.fighter.second_wind", "second_wind")
def _second_wind() -> list[dict[str, Any]]:
    body = section("classes.md", "## Fighter", "#### Level 1: Second Wind")
    cost, n, d, cls = one(
        r"As a (Bonus Action), you can use it to regain Hit Points equal to (\d+)"
        r"(d\d+) plus your (\w+) level\.$",
        body,
    )
    a, r1, r2 = one(
        r"You regain (one) expended use when you finish a (Short) Rest, and you "
        r"regain all expended uses when you finish a (Long) Rest\.$",
        body,
    )
    return [
        economy(cost),
        {
            "dice": dice(n, d),
            "family": "healing",
            "flat_amount": None,
            "plus_class_level": f"classes.{cls.lower()}",
            "restores_all_hit_points": False,
        },
        uses("classes.fighter", "second_wind", [(r1, a), (r2, "all")]),
    ]


@entry("classes.fighter.tactical_mind", "tactical_mind")
def _tactical() -> list[dict[str, Any]]:
    a, n, d = one(
        r"When you fail an ability check, you can expend (a) use of your Second Wind "
        r"to push yourself toward success\. Rather than regaining Hit Points, you roll "
        r"(\d+)(d\d+) and add the number rolled to the ability check, potentially "
        r"turning it into a success\. If the check still fails, this use of Second "
        r"Wind isn't expended\.$",
        section("classes.md", "## Fighter", "#### Level 2: Tactical Mind"),
    )
    return [
        {
            "dice": dice(n, d),
            "family": "failed_check_bonus",
            "optional": True,
            "refunded_if_still_failed": True,
        },
        {
            "family": "feature_use_cost",
            "uses": WORD[a],
            "uses_of": ref("classes.fighter.second_wind", "second_wind"),
        },
    ]


@entry("classes.fighter.action_surge", "action_surge")
def _surge() -> list[dict[str, Any]]:
    body = section("classes.md", "## Fighter", "#### Level 2: Action Surge")
    n, ex = one(
        r"On your turn, you can take (one) additional action, except the (\w+) "
        r"action\.$",
        body,
    )
    r1, r2 = one(
        r"^Once you use this feature, you can't do so again until you finish a "
        r"(Short) or (Long) Rest\.",
        body,
    )
    return [
        {
            "activity": None,
            "cost": "action",
            "count": WORD[n],
            "excluding": [f"glossary.{ex.lower()}"],
            "family": "action_allowance",
            "per": "turn",
        },
        uses(
            "classes.fighter",
            "classes.fighter.action_surge",
            [(r1, "all"), (r2, "all")],
        ),
    ]


@entry("classes.fighter.champion.improved_critical", "improved_critical")
def _improved_critical() -> list[dict[str, Any]]:
    (low,) = one(
        r"^Your attack rolls with weapons and Unarmed Strikes can score a Critical "
        r"Hit on a roll of (\d+) or 20 on the d20\.$",
        section(
            "classes.md",
            "### Fighter Subclass: Champion",
            "#### Level 3: Improved Critical",
        ),
    )
    return [
        {
            "change": "threshold_lowered",
            "family": "critical_hit_rule",
            "made_with": ["weapon", "unarmed_strike"],
            "threshold": int(low),
        }
    ]


# --- Paladin -----------------------------------------------------------------

CHANNEL = ref("classes.paladin.channel_divinity", "channel_divinity")


@entry("classes.paladin.channel_divinity", "channel_divinity")
def _channel() -> list[dict[str, Any]]:
    body = section("classes.md", "## Paladin", "#### Level 3: Channel Divinity")
    a, r1, r2 = one(
        r"You regain (one) of its expended uses when you finish a (Short) Rest, and "
        r"you regain all expended uses when you finish a (Long) Rest\.",
        body,
    )
    # Divine Sense's cost sits here, on the Channel Divinity that owns the uses
    # (Codex SRD reading, codex_srd_readings_c28; not an Owner ruling): it is the
    # effect the class starts with, and each use creates one effect (:5588).
    (option,) = one(
        r"You start with one such effect: (Divine Sense), which is described below\. "
        r".*Each time you use this class's Channel Divinity, you choose which effect "
        r"from this class to create\.$",
        body,
    )
    return [
        uses("classes.paladin", "channel_divinity", [(r1, a), (r2, "all")]),
        {
            "family": "option_use_cost",
            "option": ref(
                "classes.paladin.channel_divinity", option.lower().replace(" ", "_")
            ),
            "uses": 1,
        },
    ]


@entry("classes.paladin.channel_divinity", "divine_sense")
def _divine_sense() -> list[dict[str, Any]]:
    cost, t1, t2, t3, minutes, feet = one(
        r"^_Divine Sense\._ As a (Bonus Action), you can open your awareness to detect "
        r"(\w+)s, (\w+)s, and (\w+)\. For the next (\d+) minutes or until you have the "
        r"Incapacitated condition, you know the location of any creature of those "
        r"types within (\d+) feet of yourself, and you know its creature type\. Within "
        r"the same radius, you also detect the presence of any place or object that "
        r"has been consecrated or desecrated",
        section("classes.md", "## Paladin", "#### Level 3: Channel Divinity"),
    )
    # Its cost is not here: it is option_use_cost on channel_divinity (_channel).
    return [
        economy(cost),
        {
            "creature_types": sorted(t.lower() for t in (t1, t2, t3)),
            "detects_consecrated_or_desecrated": True,
            "ends_if_incapacitated": True,
            "family": "creature_detection",
            "lasts_minutes": int(minutes),
            "reveals": ["location", "creature_type"],
            "within_ft": int(feet),
        },
    ]


@entry("classes.paladin.lay_on_hands", "lay_on_hands")
def _lay_on_hands() -> list[dict[str, Any]]:
    body = section("classes.md", "## Paladin", "#### Level 1: Lay On Hands")
    rest, times, cls = one(
        r"You have a pool of healing power that replenishes when you finish a (Long) "
        r"Rest\. With that pool, you can restore a total number of Hit Points equal to "
        r"(five) times your (\w+) level\.$",
        body,
    )
    (cost,) = one(
        r"^As a (Bonus Action), you can touch a creature \(which could be yourself\) "
        r"and draw power from the pool of healing to restore a number of Hit Points to "
        r"that creature, up to the maximum amount remaining in the pool\.$",
        body,
    )
    pts, cond = one(
        r"^You can also expend (\d+) Hit Points from the pool of healing power to "
        r"remove the (\w+) condition from the creature; those points don't also "
        r"restore Hit Points to the creature\.$",
        body,
    )
    return [
        economy(cost),
        {
            "any_amount_up_to_remaining": True,
            "cure": {
                "condition": cond.lower(),
                "cost": int(pts),
                "restores_hit_points": False,
            },
            "cure_combines_with_amount": True,
            "family": "healing_pool",
            "pool": {
                "class_record_key": f"classes.{cls.lower()}",
                "times": {"five": 5}[times],
            },
            "replenished_on": REST[rest],
            "touch": True,
        },
    ]


@entry("classes.paladin.oath_of_devotion.sacred_weapon", "sacred_weapon")
def _sacred_weapon() -> list[dict[str, Any]]:
    (n,) = one(
        r"^When you take the Attack action, you can expend (one) use of your Channel "
        r"Divinity to imbue",
        section(
            "classes.md",
            "### Paladin Subclass: Oath of Devotion",
            "#### Level 3: Sacred Weapon",
        ),
    )
    return [{"family": "feature_use_cost", "uses": WORD[n], "uses_of": CHANNEL}]


# --- Rules Glossary and Playing the Game ------------------------------------


def _unarmed() -> list[str]:
    return section("rules-glossary.md", "#### Unarmed Strike")


@entry("glossary.unarmed_strike", "grapple_option")
def _grapple() -> list[dict[str, Any]]:
    a1, a2, base, ab, sizes = one(
        r"^_Grapple\._ The target must succeed on a (\w+) or (\w+) saving throw \(it "
        r"chooses which\), or it has the Grappled condition\. The DC for the saving "
        r"throw and any escape attempts equals (\d+) plus your (\w+) modifier and "
        r"Proficiency Bonus\. This grapple is possible only if the target is no more "
        r"than (one) size larger than you and if you have a hand free to grab it\.",
        _unarmed(),
    )
    return [
        {
            "dc": save_dc(base, ab),
            "dc_is_escape_dc": True,
            "family": "unarmed_strike_option",
            "push_ft": None,
            "requires_free_hand": True,
            "save_abilities": [a1.lower(), a2.lower()],
            "shove_outcomes": [],
            "target_chooses_ability": True,
            "target_max_sizes_larger": WORD[sizes],
        }
    ]


@entry("glossary.unarmed_strike", "shove_option")
def _shove() -> list[dict[str, Any]]:
    a1, a2, feet, base, ab, sizes = one(
        r"^_Shove\._ The target must succeed on a (\w+) or (\w+) saving throw \(it "
        r"chooses which\), or you either push it (\d+) feet away or cause it to have "
        r"the Prone condition\. The DC for the saving throw equals (\d+) plus your "
        r"(\w+) modifier and Proficiency Bonus\. This shove is possible only if the "
        r"target is no more than (one) size larger than you\.$",
        _unarmed(),
    )
    return [
        {
            "dc": save_dc(base, ab),
            "dc_is_escape_dc": False,
            "family": "unarmed_strike_option",
            "push_ft": int(feet),
            "requires_free_hand": False,
            "save_abilities": [a1.lower(), a2.lower()],
            "shove_outcomes": ["push", "prone"],
            "target_chooses_ability": True,
            "target_max_sizes_larger": WORD[sizes],
        }
    ]


@entry("glossary.grappling", "ending_a_grapple")
def _escape() -> list[dict[str, Any]]:
    a1, s1, a2, s2 = one(
        r"^_Ending a Grapple\._ A Grappled creature can use its action to make a "
        r"(\w+) \((\w+)\) or (\w+) \((\w+)\) check against the grapple's escape DC, "
        r"ending the condition on itself on a success\. The condition also ends if "
        r"the grappler has the Incapacitated condition or if the distance between the "
        r"Grappled target and the grappler exceeds the grapple's range\. In addition, "
        r"the grappler can release the target at any time \(no action required\)\.$",
        section("rules-glossary.md", "#### Grappling"),
    )
    return [
        {
            "checks": [
                {
                    "ability": a.lower(),
                    "actor": "subject",
                    "context": "ability_check",
                    "skill": s.lower(),
                }
                for a, s in ((a1, s1), (a2, s2))
            ],
            "cost": "action",
            "ends_beyond_range": True,
            "ends_if_grappler_incapacitated": True,
            "escape_dc_of": ref("glossary.unarmed_strike", "grapple_option"),
            "family": "grapple_escape",
            "grappler_can_release_freely": True,
        }
    ]


@entry("glossary.short_rest", "benefits")
def _short_rest() -> list[dict[str, Any]]:
    ab, least = one(
        r"^\*\*Spend Hit Point Dice\.\*\* You can spend one or more of your Hit Point "
        r"Dice to regain Hit Points\. For each Hit Point Die you spend in this way, "
        r"roll the die and add your (\w+) modifier to it\. You regain Hit Points equal "
        r"to the total \(minimum of (\d+) Hit Point\)\. You can decide to spend an "
        r"additional Hit Point Die after each roll\.$",
        section("rules-glossary.md", "#### Short Rest"),
    )
    return [
        {
            "adds": ab.lower(),
            "decide_after_each_roll": True,
            "family": "hit_point_dice_spend",
            "minimum_per_die": int(least),
            "on": "short_rest",
        }
    ]


@entry("glossary.long_rest", "benefits")
def _long_rest() -> list[dict[str, Any]]:
    body = section("rules-glossary.md", "#### Long Rest")
    one(
        r"^\*\*Regain All HP\.\*\* You regain all lost Hit Points and all spent Hit "
        r"Point Dice\. If your Hit Point maximum was reduced, it returns to normal\.$",
        body,
    )
    one(
        r"^\*\*Ability Scores Restored\.\*\* If any of your ability scores were "
        r"reduced, they return to normal\.$",
        body,
    )
    return [
        {"family": "rest_benefit", "kind": k, "on": "long_rest"}
        for k in (
            "regain_all_spent_hit_point_dice",
            "restore_hit_point_maximum",
            "restore_reduced_ability_scores",
        )
    ]


@entry("play.damage_and_healing", "duration")
def _temp_duration() -> list[dict[str, Any]]:
    (rest,) = one(
        r"^Temporary Hit Points last until they're depleted or you finish a (Long) "
        r"Rest",
        section("playing-the-game.md", "### Temporary Hit Points", "#### Duration"),
    )
    return [
        {"family": "rest_benefit", "kind": "end_temporary_hit_points", "on": REST[rest]}
    ]


@entry("glossary.hide", "discern_sight")
def _hide() -> list[dict[str, Any]]:
    one(
        r"; if you can see a creature, you can discern whether it can see you\.$",
        section("rules-glossary.md", "#### Hide [Action]"),
    )
    return [{"family": "perception_rule", "rule": "discern_whether_seen"}]


@entry("glossary.invisible", "concealed")
def _invisible() -> list[dict[str, Any]]:
    one(
        r"^_Concealed\._ You aren't affected by any effect that requires its target "
        r"to be seen unless the effect's creator can somehow see you\. Any equipment "
        r"you are wearing or carrying is also concealed\.$",
        section("rules-glossary.md", "#### Invisible [Condition]"),
    )
    return [
        {"family": "perception_rule", "rule": "unaffected_by_seen_target_effects"},
        {"family": "perception_rule", "rule": "worn_and_carried_concealed"},
    ]


@entry("glossary.prone", "attacks_against_affected")
def _prone() -> list[dict[str, Any]]:
    near, far = one(
        r"^_Attacks Affected\._ You have Disadvantage on attack rolls\. An attack "
        r"roll against you has (Advantage) if the attacker is within 5 feet of you\. "
        r"Otherwise, that attack roll has (Disadvantage)\.$",
        section("rules-glossary.md", "#### Prone [Condition]"),
    )
    return [
        {
            "family": "advantage",
            "roll": {
                "ability": None,
                "actor": "against_subject",
                "context": "attack_roll",
            },
            "state": s.lower(),
        }
        for s in (near, far)
    ]


# --- Flight (increment 13): glossary :806, :810, :899 ----------------------


def flight(rule: str, **fields: Any) -> dict[str, Any]:
    out = {"fall_conditions": [], "fall_on_fly_speed_zero": False}
    out |= {"family": "flight_rule", "hover_holds_against": None, "rule": rule}
    return out | fields


def falling_ref() -> dict[str, str]:
    """Flying's own fall rule, which hovering holds against: C27 must hold it."""
    rep = json.loads(C27.read_bytes())["representation"]
    key = ("glossary.flying", "falling")
    assert key in {(x["record_key"], x["semantic_key"]) for x in rep["components"]}
    return ref(*key)


@entry("glossary.fly_speed", "fly_speed_use")
def _fly_speed() -> list[dict[str, Any]]:
    one(
        r"^A Fly Speed can be used to travel through the air\. While you have a Fly "
        r"Speed, you can stay aloft until you land, fall, or die\.",
        section("rules-glossary.md", "#### Fly Speed"),
    )
    return [
        flight("fly_speed_travels_through_air"),
        flight("aloft_until_land_fall_or_die"),
    ]


@entry("glossary.flying", "falling")
def _flying() -> list[dict[str, Any]]:
    a, b, zero = one(
        r"While flying, you fall if you have the (\w+) or (\w+) condition or your "
        r"(Fly Speed is reduced to 0)\. You can stay aloft in those circumstances "
        r"if you can hover\.",
        section("rules-glossary.md", "#### Flying"),
    )
    return [
        flight(
            "falls_on_trigger",
            fall_conditions=sorted(x.lower() for x in (a, b)),
            fall_on_fly_speed_zero=bool(zero),
        ),
        flight("hover_holds_aloft", hover_holds_against=falling_ref()),
    ]


@entry("glossary.hover", "hovering")
def _hover() -> list[dict[str, Any]]:
    one(
        r"^Some creatures can hover, as noted in their stat blocks, and some spells "
        r"and other effects grant the ability to hover\. Hovering while flying "
        r"prevents you from falling in certain circumstances\.",
        section("rules-glossary.md", "#### Hover"),
    )
    return [
        flight("hover_holds_aloft", hover_holds_against=falling_ref()),
        flight("hover_from_stat_block_or_effect"),
    ]


# --- Equipment and character origins ---------------------------------------


@entry("equipment.adventuring_gear.potion_of_healing", "potion_of_healing")
def _potion() -> list[dict[str, Any]]:
    cost, n, d, plus = one(
        r"As a (Bonus Action), you can drink it or administer it to another creature "
        r"within 5 feet of yourself\. The creature that drinks the magical red fluid "
        r"in this vial regains (\d+)(d\d+) \+ (\d+) Hit Points\.$",
        section("equipment.md", "#### Potion of Healing"),
    )
    return [
        economy(cost),
        {
            "dice": dice(n, d, int(plus)),
            "family": "healing",
            "flat_amount": None,
            "restores_all_hit_points": False,
        },
    ]


def _save_advantage(species: str, trait: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        state, cond = one(
            rf"^_{trait}\._ You have (Advantage) on saving throws you make to avoid or "
            r"end the (\w+) condition\.$",
            section("character-origins.md", f"#### {species}"),
        )
        return [
            {
                "condition": cond.lower(),
                "family": "condition_save_advantage",
                "state": state.lower(),
            }
        ]

    return fn


ENTRIES.append(
    ("character_origins.halfling", "brave", _save_advantage("Halfling", "Brave"))
)
ENTRIES.append(
    ("character_origins.elf", "fey_ancestry", _save_advantage("Elf", "Fey Ancestry"))
)


def _darkvision(species: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        (feet,) = one(
            r"^_Darkvision\._ You have Darkvision with a range of (\d+) feet\.",
            section("character-origins.md", f"#### {species}"),
        )
        return [
            {
                "can_perceive": True,
                "family": "sensory_capability",
                "range_feet": int(feet),
                "sense": "darkvision",
            }
        ]

    return fn


for _sp in ("Dragonborn", "Dwarf", "Elf", "Gnome", "Orc", "Tiefling"):
    ENTRIES.append((f"character_origins.{_sp.lower()}", "darkvision", _darkvision(_sp)))


@entry("character_origins.gnome", "gnomish_cunning")
def _gnomish() -> list[dict[str, Any]]:
    abilities = one(
        r"^_Gnomish Cunning\._ You have Advantage on (\w+), (\w+), and (\w+) saving "
        r"throws\.$",
        section("character-origins.md", "#### Gnome"),
    )
    return [
        {
            "family": "advantage",
            "roll": {
                "ability": a.lower(),
                "actor": "subject",
                "context": "saving_throw",
            },
            "state": "advantage",
        }
        for a in abilities
    ]


@entry("character_origins.dragonborn", "draconic_flight")
def _flight() -> list[dict[str, Any]]:
    (rest,) = one(
        r"Once you use this trait, you can't use it again until you finish a (Long) "
        r"Rest\.$",
        section("character-origins.md", "#### Dragonborn"),
    )
    return [
        {"family": "uses_until_rest", "regained_on_finishing": [REST[rest]], "uses": 1}
    ]


# --- Increment 4: sizes, rule statements, riders, Healer's Kit ---------------

#: Schema 40's CreatureSize order.
SIZES = ["tiny", "small", "medium", "large", "huge", "gargantuan"]


def _size(species: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        a, b = one(
            r"^\*\*Size:\*\* (Small|Medium) \(about [^)]*\)(?: or (Small|Medium) "
            r"\(about [^)]*\), chosen when you select this species)?$",
            section("character-origins.md", f"#### {species}"),
        )
        sizes = sorted({a.lower(), *([b.lower()] if b else [])}, key=SIZES.index)
        return [{"family": "character_size", "sizes": sizes}]

    return fn


for _sp in (
    "Dragonborn",
    "Dwarf",
    "Elf",
    "Gnome",
    "Goliath",
    "Halfling",
    "Human",
    "Orc",
    "Tiefling",
):
    ENTRIES.append((f"character_origins.{_sp.lower()}", "size", _size(_sp)))


def _half_move(
    when: str, after: str, *heads: str
) -> Callable[[], list[dict[str, Any]]]:
    """*when*: the printed moment (a regex) after which the move is allowed;
    *after*: schema 40's FeatureEvent member naming it."""

    def fn() -> list[dict[str, Any]]:
        one(
            rf"^{when}, you (?:can )?move up to half your Speed without provoking "
            r"Opportunity Attacks\.$",
            section("classes.md", *heads),
        )
        return [{"after": after, "family": "half_speed_unprovoked_move"}]

    return fn


ENTRIES += [
    (
        "classes.fighter.tactical_shift",
        "tactical_shift",
        _half_move(
            "Whenever you activate your Second Wind with a Bonus Action",
            "second_wind_activated_with_bonus_action",
            "## Fighter",
            "#### Level 5: Tactical Shift",
        ),
    ),
    (
        "classes.fighter.champion.remarkable_athlete",
        "remarkable_athlete",
        _half_move(
            "In addition, immediately after you score a Critical Hit",
            "critical_hit_scored",
            "### Fighter Subclass: Champion",
            "#### Level 3: Remarkable Athlete",
        ),
    ),
    (
        "classes.rogue.cunning_strike",
        "withdraw_cost_1d6",
        _half_move(
            r"_Withdraw \(Cost: 1d6\)\._ Immediately after the attack",
            "cunning_strike_attack_made",
            "## Rogue",
            "#### Level 5: Cunning Strike",
        ),
    ),
]


def rider(
    ability: str,
    dc_of: dict[str, str],
    *,
    condition: str | None = None,
    push_ft: int | None = None,
    max_size: str | None = None,
    lasts: dict[str, Any] | None = None,
    repeat: bool = False,
) -> dict[str, Any]:
    return {
        "dc_of": dc_of,
        "family": "save_rider",
        "lasts": lasts,
        "on_failure_condition": condition,
        "on_failure_push_ft": push_ft,
        "repeat_save_at_end_of_target_turns": repeat,
        "save_ability": ability.lower(),
        "target_max_size": max_size,
    }


OPEN_HAND = (
    "### Monk Subclass: Warrior of the Open Hand",
    "#### Level 3: Open Hand Technique",
)


def _open_hand_dc() -> dict[str, str]:
    """Push and Topple print no DC. They ride a Flurry of Blows hit, which costs
    a Focus Point, and Monk's Focus states the DC of features using Focus
    (readings_to_check.open_hand_dc_is_monks_focus_dc: a Codex reading)."""
    one(
        r"^Some features that use Focus Points require your target to make a saving "
        r"throw\. The save DC equals 8 plus your Wisdom modifier and Proficiency "
        r"Bonus\.$",
        section("classes.md", "## Monk", "#### Level 2: Monk's Focus"),
    )
    one(
        r"^Whenever you hit a creature with an attack granted by your Flurry of Blows,",
        section("classes.md", *OPEN_HAND),
    )
    return FOCUS


@entry("classes.monk.warrior_of_the_open_hand.open_hand_technique", "push")
def _push() -> list[dict[str, Any]]:
    ability, feet = one(
        r"^\*\*Push\.\*\* The target must succeed on a (Strength) saving throw or be "
        r"pushed up to (\d+) feet away from you\.$",
        section("classes.md", *OPEN_HAND),
    )
    return [rider(ability, _open_hand_dc(), push_ft=int(feet))]


@entry("classes.monk.warrior_of_the_open_hand.open_hand_technique", "topple")
def _topple() -> list[dict[str, Any]]:
    ability, cond = one(
        r"^\*\*Topple\.\*\* The target must succeed on a (Dexterity) saving throw or "
        r"have the (Prone) condition\.$",
        section("classes.md", *OPEN_HAND),
    )
    return [rider(ability, _open_hand_dc(), condition=cond.lower())]


CUNNING = ("## Rogue", "#### Level 5: Cunning Strike")
CUNNING_DC = ref("classes.rogue.cunning_strike", "cunning_strike")


def _cunning_dc() -> dict[str, str]:
    one(
        r"^If a Cunning Strike effect requires a saving throw, the DC equals 8 plus "
        r"your Dexterity modifier and Proficiency Bonus\.$",
        section("classes.md", *CUNNING),
    )
    return CUNNING_DC


@entry("classes.rogue.cunning_strike", "poison_cost_1d6")
def _poison() -> list[dict[str, Any]]:
    ability, cond, n, unit = one(
        r"^_Poison \(Cost: 1d6\)\._ You add a toxin to your strike, forcing the "
        r"target to make a (Constitution) saving throw\. On a failed save, the target "
        r"has the (Poisoned) condition for (\d+) (minute)\. At the end of each of its "
        r"turns, the Poisoned target repeats the save, ending the effect on itself on "
        r"a success\.$",
        section("classes.md", *CUNNING),
    )
    lasts = {"amount": int(n), "or_until": None, "unit": unit}
    return [
        rider(ability, _cunning_dc(), condition=cond.lower(), lasts=lasts, repeat=True)
    ]


@entry("classes.rogue.cunning_strike", "trip_cost_1d6")
def _trip() -> list[dict[str, Any]]:
    size, ability, cond = one(
        r"^_Trip \(Cost: 1d6\)\._ If the target is (Large) or smaller, it must "
        r"succeed on a (Dexterity) saving throw or have the (Prone) condition\.$",
        section("classes.md", *CUNNING),
    )
    return [
        rider(ability, _cunning_dc(), condition=cond.lower(), max_size=size.lower())
    ]


@entry("equipment.adventuring_gear.healers_kit", "healers_kit")
def _healers_kit() -> list[dict[str, Any]]:
    n, action, k, hp = one(
        r"^A Healer's Kit has (ten) uses\. As a (Utilize) action, you can expend "
        r"(one) of its uses to stabilize an Unconscious creature that has (\d+) Hit "
        r"Points without needing to make a Wisdom \(Medicine\) check\.$",
        section("equipment.md", "#### Healer's Kit"),
    )
    return [
        {"family": "item_uses", "uses": {"ten": 10}[n]},
        {
            "action": f"glossary.{action.lower()}",
            "expends_uses": WORD[k],
            "family": "item_stabilization",
            "outcome": "stable",
            "target_at_hit_points": int(hp),
        },
    ]


@entry("glossary.grappling", "one_grapple_per_hand")
def _one_grapple() -> list[dict[str, Any]]:
    one(
        r"^_One Grapple per Hand\._ A creature must have a hand free to grapple "
        r"another creature\. .* Whatever part a grappler uses, it can grapple only "
        r"one creature at a time with that part, and the grappler can't use that "
        r"part to target another creature unless it ends the grapple\.$",
        section("rules-glossary.md", "#### Grappling"),
    )
    return [
        {"family": "grapple_rule", "rule": r}
        for r in (
            "requires_free_hand",
            "one_creature_per_part",
            "part_cant_target_others",
        )
    ]


@entry("glossary.dead", "dead")
def _dead() -> list[dict[str, Any]]:
    one(
        r"^A dead creature has no Hit Points and can't regain them unless it is "
        r"first revived by magic",
        section("rules-glossary.md", "#### Dead"),
    )
    return [{"family": "hit_point_rule", "rule": "dead_no_hit_points_until_revived"}]


TEMP = ("playing-the-game.md", "### Temporary Hit Points")


@entry("play.damage_and_healing", "no_stacking_temporary")
def _no_stacking() -> list[dict[str, Any]]:
    one(
        r"^Temporary Hit Points can't be added together\. If you have Temporary Hit "
        r"Points and receive more of them, you decide whether to keep the ones you "
        r"have or to gain the new ones\.",
        section(*TEMP),
    )
    return [{"family": "hit_point_rule", "rule": "temporary_dont_stack_keep_or_gain"}]


@entry("play.damage_and_healing", "not_hit_points_or_healing")
def _not_hit_points() -> list[dict[str, Any]]:
    body = section(*TEMP)
    one(
        r"^Temporary Hit Points can't be added to your Hit Points, healing can't "
        r"restore them, and receiving Temporary Hit Points doesn't count as "
        r"healing\.",
        body,
    )
    one(
        r"^If you have 0 Hit Points, receiving Temporary Hit Points doesn't restore "
        r"you to consciousness\.",
        body,
    )
    return [
        {"family": "hit_point_rule", "rule": r}
        for r in (
            "temporary_not_added_to_hit_points",
            "temporary_not_restored_by_healing",
            "temporary_not_healing",
            "temporary_no_consciousness_at_zero",
        )
    ]


@entry("glossary.heavily_obscured", "heavily_obscured")
def _heavily() -> list[dict[str, Any]]:
    (cond,) = one(
        r"^You have the (Blinded) condition while trying to see something in a "
        r"Heavily Obscured space\.",
        section("rules-glossary.md", "#### Heavily Obscured"),
    )
    return [
        {"condition": cond.lower(), "effect": "applies", "family": "condition_effect"}
    ]


def _glossary_lightly() -> tuple[dict[str, Any], str]:
    state, ability, skill, sense = one(
        r"^You have (Disadvantage) on (Wisdom) \((Perception)\) checks to (see) "
        r"something in a Lightly Obscured space\.",
        section("rules-glossary.md", "#### Lightly Obscured"),
    )
    fact = roll_state(
        state, "subject", "ability_check", ability.lower(), skill=skill.lower()
    )
    return fact, {"see": "sight"}[sense]


@entry("glossary.lightly_obscured", "lightly_obscured")
def _lightly() -> list[dict[str, Any]]:
    return [_glossary_lightly()[0]]


# --- Increment 6: triggers, riders, kits, light, senses, Dragonborn ---------
#
# Entries here may add to a component an earlier entry already names
# (``printed`` merges them); the vocabulary is schema 40's, the values are read
# from the sentence each entry quotes.

_EQUIPMENT: set[tuple[str, str]] = set()


def equipment_ref(name: str, plural: bool = False) -> dict[str, str]:
    """The accepted C27 equipment component an SRD item name names. The
    equipment chapter titles some items "Noun, Adjective" ("Clothes,
    Traveler's"); a plural count names the singular item."""
    if not _EQUIPMENT:
        rep = json.loads(C27.read_bytes())["representation"]
        _EQUIPMENT.update(
            (x["record_key"], x["semantic_key"])
            for x in rep["components"]
            if x["record_key"].startswith("equipment.")
        )
    heads = {
        x[5:].split(" (")[0] for x in lines("equipment.md") if x.startswith("#### ")
    }
    forms = [name]
    words = name.split(" ")
    if len(words) == 2 and f"{words[1]}, {words[0]}" in heads:
        forms.append(f"{words[1]}, {words[0]}")
    slugs = set()
    for f in forms:
        s = re.sub(r"[^a-z0-9]+", "_", f.lower().replace("'", "")).strip("_")
        slugs |= {s, s[:-1], s[:-2]} if plural else {s}
    hits = sorted(
        (r, k)
        for r, k in _EQUIPMENT
        if k in slugs and (r.endswith("." + k) or r.count(".") == 1)
    )
    assert len(hits) == 1, (name, hits)
    return ref(*hits[0])


def kit(text: str) -> dict[str, Any]:
    """``starting_equipment`` from a printed "(A) …, and N GP; or (B) N GP"."""
    options = []
    for label, body in re.findall(r"\(([A-C])\) (.*?)(?:; or |; |$)", text):
        parts = [p.removeprefix("and ") for p in body.split(", ")]
        (gp,) = re.fullmatch(r"(\d+) GP", parts.pop()).groups()  # type: ignore[union-attr]
        items = []
        for p in parts:
            m = re.fullmatch(r"(?:(\d+) )?(.+?)(?: \(([^)]+)\))?", p)
            assert m, p
            qty, name, paren = int(m[1] or 1), m[2], m[3]
            chosen = False
            if name.endswith(" chosen for the tool proficiency above"):
                name, chosen = (
                    name.removesuffix(" chosen for the tool proficiency above"),
                    True,
                )
            if paren == "same as above":
                paren, chosen = None, True
            if paren and (sheets := re.fullmatch(r"(\d+) sheets", paren)):
                paren, qty = None, int(sheets[1])
            items.append(
                {
                    "any_of": [equipment_ref(n, qty > 1) for n in name.split(" or ")],
                    "as_chosen_tool_proficiency": chosen,
                    "detail": paren,
                    "quantity": qty,
                }
            )
        options.append({"gold_pieces": int(gp), "items": items, "label": label})
    assert [o["label"] for o in options] == list("ABC"[: len(options)]), text
    return {"family": "starting_equipment", "options": options}


def _class_kit(cls: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        (text,) = one(
            r"^\s*<td>Choose A(?:, B,)? or [BC]: (.*)</td>$",
            section("classes.md", f"## {cls}"),
        )
        return [kit(text)]

    return fn


def _background_kit(bg: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        (text,) = one(
            r"^\*\*Equipment:\*\* _Choose A or B:_ (.*)$",
            section("character-origins.md", f"#### {bg}"),
        )
        return [kit(text)]

    return fn


for _cls in ("Barbarian", "Fighter", "Monk", "Paladin", "Ranger", "Rogue"):
    ENTRIES.append((f"classes.{_cls.lower()}", "core_traits", _class_kit(_cls)))
for _bg in ("Acolyte", "Criminal", "Sage", "Soldier"):
    ENTRIES.append(
        (f"character_origins.{_bg.lower()}", "equipment", _background_kit(_bg))
    )

#: "your next turn" is the feature user's (subject), "its" the target's.
TURN_OF = {"your": "subject", "its": "target"}


def until_start(whose: str) -> dict[str, str]:
    return {"turn": "next", "turn_of": TURN_OF[whose], "until": "start_of_turn"}


def trigger(when: str, on: str, *heads: str) -> Callable[[], list[dict[str, Any]]]:
    """``feature_trigger``: *when* is the printed moment (a regex), *on* the
    FeatureEvent member naming it; "Once per turn" sets once_per_turn."""

    def fn() -> list[dict[str, Any]]:
        (found,) = one(rf"(?:^|\. )({when}),", section("classes.md", *heads))
        once = found.startswith("Once per turn")
        return [{"family": "feature_trigger", "on": on, "once_per_turn": once}]

    return fn


RECKLESS = ("## Barbarian", "#### Level 2: Reckless Attack")
STUNNING = ("## Monk", "#### Level 5: Stunning Strike")
SACRED = ("### Paladin Subclass: Oath of Devotion", "#### Level 3: Sacred Weapon")
ENTRIES += [
    (
        "classes.barbarian.reckless_attack",
        "reckless_attack",
        trigger(
            r"When you make your first attack roll on your turn",
            "first_attack_roll_on_own_turn",
            *RECKLESS,
        ),
    ),
    (
        "classes.monk.stunning_strike",
        "stunning_strike",
        trigger(
            r"Once per turn when you hit a creature with a Monk weapon or an Unarmed "
            r"Strike",
            "hit_with_monk_weapon_or_unarmed_strike",
            *STUNNING,
        ),
    ),
    (
        "classes.monk.warrior_of_the_open_hand.open_hand_technique",
        "open_hand_technique",
        trigger(
            r"Whenever you hit a creature with an attack granted by your Flurry of "
            r"Blows",
            "flurry_of_blows_hit",
            *OPEN_HAND,
        ),
    ),
    (
        "classes.paladin.oath_of_devotion.sacred_weapon",
        "sacred_weapon",
        trigger(r"When you take the Attack action", "attack_action_taken", *SACRED),
    ),
    (
        "classes.rogue.cunning_strike",
        "cunning_strike",
        trigger(
            r"When you deal Sneak Attack damage", "sneak_attack_damage_dealt", *CUNNING
        ),
    ),
]


@entry("classes.barbarian.reckless_attack", "reckless_attack")
def _reckless() -> list[dict[str, Any]]:
    mine, ability, whose, theirs = one(
        r"Doing so gives you (Advantage) on attack rolls using (Strength) until the "
        r"start of (your) next turn, but attack rolls against you have (Advantage) "
        r"during that time\.$",
        section("classes.md", *RECKLESS),
    )
    return [
        {
            **roll_state(mine, "subject", "attack_roll"),
            "attack_ability": ability.lower(),
        },
        roll_state(theirs, "against_subject", "attack_roll"),
        {"duration": until_start(whose), "family": "effect_lasts"},
    ]


@entry("classes.monk.stunning_strike", "stunning_strike")
def _stunning_rider() -> list[dict[str, Any]]:
    ability, cond, w1, w2 = one(
        r"The target must make a (Constitution) saving throw\. On a failed save, the "
        r"target has the (Stunned) condition until the start of (your) next turn\. On "
        r"a successful save, the target's Speed is halved until the start of (your) "
        r"next turn, and the next attack roll made against the target before then "
        r"has Advantage\.$",
        section("classes.md", *STUNNING),
    )
    assert w1 == w2
    return [
        {
            "dc_of": FOCUS,
            "effects": ["speed_halved", "next_attack_roll_against_has_advantage"],
            "family": "turn_rider",
            "on_failure_condition": cond.lower(),
            "save_ability": ability.lower(),
            "until": until_start(w1),
        }
    ]


@entry("classes.monk.warrior_of_the_open_hand.open_hand_technique", "addle")
def _addle() -> list[dict[str, Any]]:
    (whose,) = one(
        r"^\*\*Addle\.\*\* The target can't make Opportunity Attacks until the start "
        r"of (its) next turn\.$",
        section("classes.md", *OPEN_HAND),
    )
    return [
        {
            "dc_of": None,
            "effects": ["no_opportunity_attacks"],
            "family": "turn_rider",
            "on_failure_condition": None,
            "save_ability": None,
            "until": until_start(whose),
        }
    ]


@entry(
    "classes.monk.warrior_of_the_open_hand.open_hand_technique", "open_hand_technique"
)
def _open_hand_choice() -> list[dict[str, Any]]:
    body = section("classes.md", *OPEN_HAND)
    one(r"you can impose (one) of the following effects on that target\.$", body)
    names = [m[1].lower() for x in body if (m := re.match(r"^\*\*(\w+)\.\*\*", x))]
    return [{"family": "effect_option_choice", "options": names}]


@entry("classes.rogue.cunning_strike", "cunning_strike")
def _cunning_choice() -> list[dict[str, Any]]:
    body = section("classes.md", *CUNNING)
    one(r"you can add (one) of the following Cunning Strike effects\.", body)
    names = [
        f"{m[1].lower()}_cost_{m[2]}d6"
        for x in body
        if (m := re.match(r"^_(\w+) \(Cost: (\d+)d6\)\._", x))
    ]
    return [{"family": "effect_option_choice", "options": names}]


def _die_cost(name: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        body = section("classes.md", *CUNNING)
        one(r"which is the number of (Sneak Attack) damage dice you must forgo", body)
        (n,) = one(rf"^_{name} \(Cost: (\d+)d6\)\._", body)
        return [
            {
                "dice": int(n),
                "family": "die_cost",
                "forgone_from": ref("classes.rogue.sneak_attack", "sneak_attack"),
            }
        ]

    return fn


for _opt in ("Poison", "Trip", "Withdraw"):
    ENTRIES.append(
        ("classes.rogue.cunning_strike", f"{_opt.lower()}_cost_1d6", _die_cost(_opt))
    )


def light(
    bright: str,
    dim: str,
    *,
    hours: str | None = None,
    fuel: str | None = None,
    shape: str = "radius",
) -> dict[str, Any]:
    assert shape in ("radius", "Cone"), shape
    return {
        "bright_radius_ft": int(bright),
        "cone": shape == "Cone",
        "dim_beyond_ft": int(dim),
        "family": "light_emission",
        "fuel": equipment_ref(fuel) if fuel else None,
        "lasts": (
            {"amount": int(hours), "or_until": None, "unit": "hour"} if hours else None
        ),
    }


@entry("classes.paladin.oath_of_devotion.sacred_weapon", "sacred_weapon")
def _sacred_light() -> list[dict[str, Any]]:
    bright, dim = one(
        r"^The weapon also emits Bright Light in a (\d+)-foot radius and Dim Light "
        r"(\d+) feet beyond that\.$",
        section("classes.md", *SACRED),
    )
    return [light(bright, dim)]


@entry("equipment.adventuring_gear", "candle")
def _candle() -> list[dict[str, Any]]:
    hours, bright, dim = one(
        r"^For (\d+) hour, a lit Candle sheds Bright Light in a (\d+)-foot radius and "
        r"Dim Light for an additional (\d+) feet\.$",
        section("equipment.md", "#### Candle"),
    )
    return [light(bright, dim, hours=hours)]


def _burns(item: str, head: str) -> None:
    def fn() -> list[dict[str, Any]]:
        fuel, bright, shape, dim = one(
            rf"^An? {item} burns (Oil) as fuel to cast Bright Light in a (\d+)-foot "
            r"(radius|Cone) and Dim Light for an additional (\d+) feet\.",
            section("equipment.md", head),
        )
        return [light(bright, dim, fuel=fuel, shape=shape)]

    ENTRIES.append((f"@{item}", "", fn))


_burns("Lamp", "#### Lamp")
_burns("Hooded Lantern", "#### Lantern, Hooded")
_burns("Bullseye Lantern", "#### Lantern, Bullseye")


@entry("equipment.adventuring_gear.torch", "torch")
def _torch() -> list[dict[str, Any]]:
    hours, bright, dim = one(
        r"^A Torch burns for (\d+) hour, casting Bright Light in a (\d+)-foot radius "
        r"and Dim Light for an additional (\d+) feet\.",
        section("equipment.md", "#### Torch"),
    )
    return [light(bright, dim, hours=hours)]


@entry("equipment.adventuring_gear.ball_bearings", "ball_bearings")
def _ball_bearings() -> list[dict[str, Any]]:
    action, square, within, dc, ability, cond, minutes = one(
        r"^As a (Utilize) action, you can spill Ball Bearings from their pouch\. They "
        r"spread to cover a level, (\d+)-foot-square area within (\d+) feet of "
        r"yourself\. A creature that enters this area for the first time on a turn "
        r"must succeed on a DC (\d+) (Dexterity) saving throw or have the (Prone) "
        r"condition\. It takes (\d+) minutes to recover the Ball Bearings\.$",
        section("equipment.md", "#### Ball Bearings"),
    )
    return [
        {
            "action": f"glossary.{action.lower()}",
            "family": "area_hazard",
            "level": True,
            "on_failure_condition": cond.lower(),
            "on_failure_damage": None,
            "on_failure_damage_type": None,
            "recover_minutes": int(minutes),
            "save_ability": ability.lower(),
            "save_dc": int(dc),
            "speed_zero_until": None,
            "square_ft": int(square),
            "within_ft": int(within),
        }
    ]


@entry("equipment.adventuring_gear.caltrops", "caltrops")
def _caltrops() -> list[dict[str, Any]]:
    action, square, within, dc, ability, dmg, kind, whose, minutes = one(
        r"^As a (Utilize) action, you can spread Caltrops from their bag to cover a "
        r"(\d+)-foot-square area within (\d+) feet of yourself\. A creature that "
        r"enters this area for the first time on a turn must succeed on a DC (\d+) "
        r"(Dexterity) saving throw or take (\d+) (Piercing) damage and have its Speed "
        r"reduced to 0 until the start of (its) next turn\. It takes (\d+) minutes to "
        r"recover the Caltrops\.$",
        section("equipment.md", "#### Caltrops"),
    )
    return [
        {
            "action": f"glossary.{action.lower()}",
            "family": "area_hazard",
            "level": False,
            "on_failure_condition": None,
            "on_failure_damage": int(dmg),
            "on_failure_damage_type": kind.lower(),
            "recover_minutes": int(minutes),
            "save_ability": ability.lower(),
            "save_dc": int(dc),
            "speed_zero_until": until_start(whose),
            "square_ft": int(square),
            "within_ft": int(within),
        }
    ]


@entry("equipment.adventuring_gear.crowbar", "crowbar")
def _crowbar() -> list[dict[str, Any]]:
    state, ability = one(
        r"^Using a Crowbar gives you (Advantage) on (Strength) checks where the "
        r"Crowbar's leverage can be applied\.$",
        section("equipment.md", "#### Crowbar"),
    )
    return [roll_state(state, "subject", "ability_check", ability.lower())]


#: Each printed light sentence -> (LightLevel, ObscurementState or None).
def _light_level(
    file: str, heads: tuple[str, ...], sentence: str, level: str, obscured: str | None
) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        one(sentence, section(file, *heads) if heads else lines(file))
        return [{"family": "light_level", "level": level, "obscurement": obscured}]

    return fn


ENTRIES += [
    (
        "glossary.bright_light",
        "bright_light",
        _light_level(
            "rules-glossary.md",
            ("#### Bright Light",),
            r"^Bright Light is normal illumination\.",
            "bright_light",
            None,
        ),
    ),
    (
        "glossary.dim_light",
        "dim_light",
        _light_level(
            "rules-glossary.md",
            ("#### Dim Light",),
            r"^An area with Dim Light is Lightly Obscured\.",
            "dim_light",
            "lightly_obscured",
        ),
    ),
    (
        "glossary.darkness",
        "darkness",
        _light_level(
            "rules-glossary.md",
            ("#### Darkness",),
            r"^An area of Darkness is Heavily Obscured\.",
            "darkness",
            "heavily_obscured",
        ),
    ),
    (
        "play.exploration",
        "light",
        _light_level(
            "playing-the-game.md",
            (),
            r"^\*\*Bright Light\.\*\* Bright Light lets most creatures see normally\.",
            "bright_light",
            None,
        ),
    ),
    (
        "play.exploration",
        "light",
        _light_level(
            "playing-the-game.md",
            (),
            r"^\*\*Dim Light\.\*\* Dim Light, also called shadows, creates a Lightly "
            r"Obscured area\.",
            "dim_light",
            "lightly_obscured",
        ),
    ),
    (
        "play.exploration",
        "light",
        _light_level(
            "playing-the-game.md",
            (),
            r"^\*\*Darkness\.\*\* Darkness creates a Heavily Obscured area\.",
            "darkness",
            "heavily_obscured",
        ),
    ),
]


def senses(
    head: str, rules: list[tuple[str, str]]
) -> Callable[[], list[dict[str, Any]]]:
    """``perception_rule`` per printed sentence (a regex) under *head*."""

    def fn() -> list[dict[str, Any]]:
        body = section("rules-glossary.md", head)
        for sentence, _ in rules:
            one(sentence, body)
        return [{"family": "perception_rule", "rule": r} for _, r in rules]

    return fn


ENTRIES += [
    (
        "glossary.darkvision",
        "darkvision",
        senses(
            "#### Darkvision",
            [
                (
                    r"you can see in Dim Light within a specified range as if it were "
                    r"Bright Light and in",
                    "sees_dim_light_as_bright_in_range",
                ),
                (
                    r"and in Darkness within that range as if it were Dim Light\.",
                    "sees_darkness_as_dim_in_range",
                ),
            ],
        ),
    ),
    (
        "glossary.blindsight",
        "blindsight",
        senses(
            "#### Blindsight",
            [
                (
                    r"Within that range, you can see anything that isn't behind "
                    r"Total Cover even if you have the Blinded condition or are in "
                    r"Darkness\.",
                    "sees_in_range_unless_total_cover",
                ),
                (
                    r"Moreover, in that range, you can see something that has the "
                    r"Invisible condition\.$",
                    "sees_invisible_in_range",
                ),
            ],
        ),
    ),
    (
        "glossary.truesight",
        "truesight",
        senses(
            "#### Truesight",
            [
                (
                    r"^\*\*Darkness\.\*\* You can see in normal and magical "
                    r"Darkness\.$",
                    "sees_in_normal_and_magical_darkness_in_range",
                ),
                (
                    r"^\*\*Invisibility\.\*\* You see creatures and objects that have "
                    r"the Invisible condition\.$",
                    "sees_invisible_in_range",
                ),
            ],
        ),
    ),
    (
        "glossary.tremorsense",
        "tremorsense",
        senses(
            "#### Tremorsense",
            [
                (
                    r"can pinpoint the location of creatures and moving objects within "
                    r"a specific range, provided that the creature with Tremorsense "
                    r"and anything it is detecting are both in contact with the same "
                    r"surface",
                    "pinpoints_on_shared_surface_in_range",
                ),
                (
                    r"^Tremorsense can't detect creatures or objects in the air,",
                    "cant_detect_in_air",
                ),
                (
                    r"and it doesn't count as a form of sight\.$",
                    "not_a_form_of_sight",
                ),
            ],
        ),
    ),
]


def by_proficiency_bonus(
    species: str, sentence: str
) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        rests = one(sentence, section("character-origins.md", f"#### {species}"))
        on = [REST[r] for r in rests if r]
        return [{"family": "uses_by_proficiency_bonus", "regained_on_finishing": on}]

    return fn


ENTRIES += [
    (
        "character_origins.dragonborn",
        "breath_weapon",
        by_proficiency_bonus(
            "Dragonborn",
            r"^You can use this Breath Weapon a number of times equal to your "
            r"Proficiency Bonus, and you regain all expended uses when you finish a "
            r"()(Long) Rest\.$",
        ),
    ),
    (
        "character_origins.goliath",
        "giant_ancestry",
        by_proficiency_bonus(
            "Goliath",
            r"you can use the chosen benefit a number of times equal to your "
            r"Proficiency Bonus, and you regain all expended uses when you finish a "
            r"()(Long) Rest:$",
        ),
    ),
    (
        "character_origins.orc",
        "adrenaline_rush",
        by_proficiency_bonus(
            "Orc",
            r"^You can use this trait a number of times equal to your Proficiency "
            r"Bonus, and you regain all expended uses when you finish a (Short) or "
            r"(Long) Rest\.$",
        ),
    ),
]


@entry("character_origins.orc", "adrenaline_rush")
def _adrenaline_dash() -> list[dict[str, Any]]:
    (action,) = one(
        r"^_Adrenaline Rush\._ You can take the (Dash) action as a Bonus Action\.",
        section("character-origins.md", "#### Orc"),
    )
    return [
        {
            "family": "bonus_action_grant",
            "grants": [f"glossary.{action.lower()}"],
            "while_gate": None,
        }
    ]


@entry("character_origins.goliath", "large_form")
def _large_form() -> list[dict[str, Any]]:
    (rest,) = one(
        r"Once you use this trait, you can't use it again until you finish a (Long) "
        r"Rest\.$",
        section("character-origins.md", "#### Goliath"),
    )
    return [
        {"family": "uses_until_rest", "regained_on_finishing": [REST[rest]], "uses": 1}
    ]


@entry("character_origins.dragonborn", "draconic_ancestry")
def _draconic_ancestry() -> list[dict[str, Any]]:
    body = section("character-origins.md", "#### Dragonborn")
    one(r"Choose the kind of dragon from the (Draconic Ancestors) table\.", body)
    text = "\n".join(body)
    (table,) = re.findall(r"<table>(.*?)</table>", text, flags=re.S)
    assert re.findall(r"<th>(.*?)</th>", table) == ["Dragon", "Damage Type"] * 2
    rows = [
        re.findall(r"<td>(.*?)</td>", r)
        for r in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S)
    ]
    rows = [r for r in rows if r]
    assert all(len(r) == 4 for r in rows), rows
    # Printed column order: the left pair down, then the right pair down.
    pairs = [(r[0], r[1]) for r in rows] + [(r[2], r[3]) for r in rows]
    return [
        {
            "family": "trait_choice",
            "options": [
                {"damage_type": t.lower(), "option": d.lower()} for d, t in pairs
            ],
        }
    ]


@entry("character_origins.dragonborn", "breath_weapon")
def _breath_weapon() -> list[dict[str, Any]]:
    body = section("character-origins.md", "#### Dragonborn")
    cone, line, wide, ability, dc, dc_ab, n, die, trait = one(
        r"^_Breath Weapon\._ When you take the Attack action on your turn, you can "
        r"replace one of your attacks with an exhalation of magical energy in either "
        r"a (\d+)-foot Cone or a (\d+)-foot Line that is (\d+) feet wide \(choose the "
        r"shape each time\)\. Each creature in that area must make a (Dexterity) "
        r"saving throw \(DC (\d+) plus your (Constitution) modifier and Proficiency "
        r"Bonus\)\. On a failed save, a creature takes (\d+)(d\d+) damage of the type "
        r"determined by your (Draconic Ancestry) trait\. On a successful save, a "
        r"creature takes half as much damage\.",
        body,
    )
    levels = one(
        r"This damage increases by 1d10 when you reach character levels (\d+) "
        r"\((\d+)d10\), (\d+) \((\d+)d10\), and (\d+) \((\d+)d10\)\.$",
        body,
    )
    lv = list(map(int, levels))
    steps = [(1, int(n)), *zip(lv[::2], lv[1::2], strict=True)]
    return [
        {
            "areas": [
                {
                    "height_ft": None,
                    "radius": False,
                    "shape": "cone",
                    "size_ft": int(cone),
                    "width_ft": None,
                },
                {
                    "height_ft": None,
                    "radius": False,
                    "shape": "line",
                    "size_ft": int(line),
                    "width_ft": int(wide),
                },
            ],
            "damage_die": die,
            "damage_type_from": ref(
                "character_origins.dragonborn", trait.lower().replace(" ", "_")
            ),
            "dc": save_dc(dc, dc_ab),
            "dice_by_character_level": [{"count": c, "level": lv} for lv, c in steps],
            "family": "area_save_attack",
            "half_on_success": True,
            "save_ability": ability.lower(),
        }
    ]


# --- Increment 8: species activations, Monk packages, riders, gear, rules -----
#
# Each entry quotes its whole printed sentence; enum members are schema 40's
# names for what the sentence states.

ORIGINS = "character-origins.md"
COST = {"Bonus Action": "bonus_action", "Reaction": "reaction", "action": "action"}


def minutes(n: str) -> dict[str, Any]:
    return {"amount": int(n), "or_until": None, "unit": "minute"}


def activation(**printed_: Any) -> dict[str, Any]:
    """``species_activation``: what the trait's sentences state; the rest is
    stated as absent."""
    out: dict[str, Any] = {
        "becomes_size": None,
        "ends_on_condition": None,
        "ends_when_subject_chooses": False,
        "family": "species_activation",
        "fly_speed_equal_to_speed": False,
        "from_character_level": None,
        "lasts": None,
        "requires_space_for_size": False,
        "sense": None,
        "sense_range_ft": None,
        "sense_requires_stone": False,
        "speed_increase_ft": None,
        "strength_check_advantage": False,
        "takes": None,
        "temporary_hit_points_proficiency_bonus": False,
    }
    assert printed_.keys() <= out.keys(), printed_
    out.update(printed_)
    return out


@entry("character_origins.dragonborn", "draconic_flight")
def _draconic_flight() -> list[dict[str, Any]]:
    level, cost, mins, cond, fly = one(
        r"^_Draconic Flight\._ When you reach character level (\d+), you can channel "
        r"draconic magic to give yourself temporary flight\. As a (Bonus Action), you "
        r"sprout spectral wings on your back that last for (\d+) minutes or until you "
        r"retract the wings \(no action required\) or have the (Incapacitated) "
        r"condition\. During that time, you have a (Fly Speed) equal to your Speed\.",
        section(ORIGINS, "#### Dragonborn"),
    )
    return [
        activation(
            ends_on_condition=cond.lower(),
            ends_when_subject_chooses=True,
            fly_speed_equal_to_speed=fly == "Fly Speed",
            from_character_level=int(level),
            lasts=minutes(mins),
        ),
        economy(cost),
    ]


@entry("character_origins.dwarf", "stonecunning")
def _stonecunning() -> list[dict[str, Any]]:
    cost, sense, feet, mins, stone = one(
        r"^_Stonecunning\._ As a (Bonus Action), you gain (Tremorsense) with a range "
        r"of (\d+) feet for (\d+) minutes\. You must be on a (stone) surface or "
        r"touching a stone surface to use this Tremorsense\.",
        section(ORIGINS, "#### Dwarf"),
    )
    return [
        activation(
            lasts=minutes(mins),
            sense=sense.lower(),
            sense_range_ft=int(feet),
            sense_requires_stone=stone == "stone",
        ),
        economy(cost),
    ]


ENTRIES.append(
    (
        "character_origins.dwarf",
        "stonecunning",
        by_proficiency_bonus(
            "Dwarf",
            r"^You can use this Bonus Action a number of times equal to your "
            r"Proficiency Bonus, and you regain all expended uses when you finish a "
            r"()(Long) Rest\.$",
        ),
    )
)


@entry("character_origins.goliath", "large_form")
def _large_form_activation() -> list[dict[str, Any]]:
    level, size, cost, mins, adv, ability, feet = one(
        r"^_Large Form\._ Starting at character level (\d+), you can change your size "
        r"to (Large) as a (Bonus Action) if you're in a big enough space\. This "
        r"transformation lasts for (\d+) minutes or until you end it \(no action "
        r"required\)\. For that duration, you have (Advantage) on (Strength) checks, "
        r"and your Speed increases by (\d+) feet\.",
        section(ORIGINS, "#### Goliath"),
    )
    assert (adv, ability) == ("Advantage", "Strength")
    return [
        activation(
            becomes_size=size.lower(),
            ends_when_subject_chooses=True,
            from_character_level=int(level),
            lasts=minutes(mins),
            requires_space_for_size=True,
            speed_increase_ft=int(feet),
            strength_check_advantage=True,
        ),
        economy(cost),
    ]


@entry("character_origins.goliath", "powerful_build")
def _powerful_build() -> list[dict[str, Any]]:
    state, cond, n = one(
        r"^_Powerful Build\._ You have (Advantage) on any ability check you make to "
        r"end the (Grappled) condition\. You also count as (one) size larger when "
        r"determining your carrying capacity\.$",
        section(ORIGINS, "#### Goliath"),
    )
    return [
        {
            **roll_state(state, "subject", "ability_check"),
            "to_end_condition": cond.lower(),
        },
        {"family": "carrying_size_bonus", "sizes_larger": WORD[n]},
    ]


def _size_allowance(name: str, sentence: str, allowance: str) -> Entry:
    def fn() -> list[dict[str, Any]]:
        (n,) = one(rf"^_{name}\._ {sentence}$", section(ORIGINS, "#### Halfling"))
        return [
            {
                "allowance": allowance,
                "family": "size_allowance",
                "larger_by_at_least": WORD[n],
            }
        ]

    return ("character_origins.halfling", name.lower().replace(" ", "_"), fn)


ENTRIES += [
    _size_allowance(
        "Halfling Nimbleness",
        r"You can move through the space of any creature that is (a) size larger "
        r"than you, but you can't stop in the same space\.",
        "move_through_space_without_stopping",
    ),
    _size_allowance(
        "Naturally Stealthy",
        r"You can take the Hide action even when you are obscured only by a "
        r"creature that is at least (one) size larger than you\.",
        "hide_obscured_by_creature",
    ),
]


@entry("character_origins.orc", "adrenaline_rush")
def _adrenaline_activation() -> list[dict[str, Any]]:
    (action,) = one(
        r"^_Adrenaline Rush\._ You can take the (Dash) action as a Bonus Action\. "
        r"When you do so, you gain a number of Temporary Hit Points equal to your "
        r"Proficiency Bonus\.$",
        section(ORIGINS, "#### Orc"),
    )
    return [
        activation(
            takes=f"glossary.{action.lower()}",
            temporary_hit_points_proficiency_bonus=True,
        )
    ]


GIANT = ref("character_origins.goliath", "giant_ancestry")


def _benefit(option: str, kind: str, **printed_: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "chosen": {"choice": GIANT, "option": option},
        "cost": None,
        "damage_type": None,
        "dice": None,
        "distance_ft": None,
        "family": "ancestry_benefit",
        "kind": kind,
        "plus_ability": None,
        "speed_reduction_ft": None,
        "target_max_size": None,
        "until": None,
    }
    assert printed_.keys() <= out.keys(), printed_
    out.update(printed_)
    return out


@entry("character_origins.goliath", "giant_ancestry")
def _giant_ancestry() -> list[dict[str, Any]]:
    body = section(ORIGINS, "#### Goliath")
    one(r"Choose one of the (following) benefits", body)
    rows = [
        m
        for x in body
        if (m := re.fullmatch(r"\*\*(.+?) \((\w+) Giant\)\.\*\* (.*)", x))
    ]
    printed_ = {m[1]: m[3] for m in rows}
    assert len(printed_) == len(rows) == 6, rows
    slug = {n: re.sub(r"[^a-z]+", "_", n.lower().replace("'", "")) for n in printed_}

    def dtype(text: str) -> str | None:
        found = re.findall(r"\d+d\d+ (\w+) damage", text)
        return found[0].lower() if found else None

    out: list[dict[str, Any]] = [
        {
            "family": "trait_choice",
            "options": [
                {"damage_type": dtype(t), "option": slug[n]}
                for n, t in printed_.items()
            ],
        }
    ]
    hit = r"When you hit a target with an attack roll and deal damage to it, you can "
    m = re.fullmatch(
        r"As a (Bonus Action), you magically teleport up to (\d+) feet to an "
        r"unoccupied space you can see\.",
        printed_["Cloud's Jaunt"],
    )
    assert m, printed_["Cloud's Jaunt"]
    out.append(
        _benefit("clouds_jaunt", "teleport", cost=COST[m[1]], distance_ft=int(m[2]))
    )
    m = re.fullmatch(
        hit + r"also deal (\d+)(d\d+) (Fire) damage to that target\.",
        printed_["Fire's Burn"],
    )
    assert m, printed_["Fire's Burn"]
    out.append(
        _benefit(
            "fires_burn",
            "hit_extra_damage",
            damage_type=m[3].lower(),
            dice=dice(m[1], m[2]),
        )
    )
    m = re.fullmatch(
        hit + r"also deal (\d+)(d\d+) (Cold) damage to that target and reduce its "
        r"Speed by (\d+) feet until the start of (your) next turn\.",
        printed_["Frost's Chill"],
    )
    assert m, printed_["Frost's Chill"]
    out.append(
        _benefit(
            "frosts_chill",
            "hit_extra_damage",
            damage_type=m[3].lower(),
            dice=dice(m[1], m[2]),
            speed_reduction_ft=int(m[4]),
            until=until_start(m[5]),
        )
    )
    m = re.fullmatch(
        r"When you hit a (Large) or smaller creature with an attack roll and deal "
        r"damage to it, you can give that target the (Prone) condition\.",
        printed_["Hill's Tumble"],
    )
    assert m, printed_["Hill's Tumble"]
    out.append(_benefit("hills_tumble", "hit_prone", target_max_size=m[1].lower()))
    m = re.fullmatch(
        r"When you take damage, you can take a (Reaction) to roll (\d+)(d\d+)\. Add "
        r"your (Constitution) modifier to the number rolled and reduce the damage by "
        r"that total\.",
        printed_["Stone's Endurance"],
    )
    assert m, printed_["Stone's Endurance"]
    out.append(
        _benefit(
            "stones_endurance",
            "damage_reduction_reaction",
            cost=COST[m[1]],
            dice=dice(m[2], m[3]),
            plus_ability=m[4].lower(),
        )
    )
    m = re.fullmatch(
        r"When you take damage from a creature within (\d+) feet of you, you can "
        r"take a (Reaction) to deal (\d+)(d\d+) (Thunder) damage to that creature\.",
        printed_["Storm's Thunder"],
    )
    assert m, printed_["Storm's Thunder"]
    out.append(
        _benefit(
            "storms_thunder",
            "damaged_retaliation_reaction",
            cost=COST[m[2]],
            damage_type=m[5].lower(),
            dice=dice(m[3], m[4]),
            distance_ft=int(m[1]),
        )
    )
    return out


@entry("classes.barbarian.path_of_the_berserker.frenzy", "frenzy")
def _frenzy() -> list[dict[str, Any]]:
    after, active, ability, die, bonus = one(
        r"^If you use (Reckless Attack) while your (Rage) is active, you deal extra "
        r"damage to the first target you hit on your turn with a (Strength)-based "
        r"attack\. To determine the extra damage, roll a number of (d6)s equal to "
        r"your (Rage Damage) bonus, and add them together\. The damage has the same "
        r"type as the weapon or Unarmed Strike used for the attack\.$",
        section("classes.md", "## Barbarian", "#### Level 3: Frenzy"),
    )
    slug = after.lower().replace(" ", "_")
    return [
        {
            "after_using": f"classes.barbarian.{slug}",
            "attack_ability": ability.lower(),
            "count_of": ref("classes.barbarian.rage", bonus.lower().replace(" ", "_")),
            "damage_type_of_attack": True,
            "die": die,
            "family": "bonus_dice_damage",
            "first_target_hit_on_turn": True,
            "while_active": f"classes.barbarian.{active.lower()}",
        }
    ]


MONK_FOCUS = ("## Monk", "#### Level 2: Monk's Focus")


def package(
    takes: list[str], times: int, uses: int | None, jump: bool = False
) -> dict[str, Any]:
    """One Bonus Action taking *takes* (*times* each), charged once."""
    return {
        "family": "bonus_action_package",
        "jump_distance_doubled": jump,
        "takes": sorted(f"glossary.{t.lower().replace(' ', '_')}" for t in takes),
        "times": times,
        "uses": uses,
        "uses_of": FOCUS if uses else None,
    }


@entry("classes.monk.monks_focus", "flurry_of_blows")
def _flurry_package() -> list[dict[str, Any]]:
    n, times, strike = one(
        r"^\*\*_Flurry of Blows\._\*\* You can expend (\d+) Focus Point to make "
        r"(two) (Unarmed Strike)s as a Bonus Action\.$",
        section("classes.md", *MONK_FOCUS),
    )
    # The Focus Point is the component's own feature_use_cost (increment 2).
    assert n == "1"
    return [package([strike], WORD[times], None)]


def grant(action: str) -> dict[str, Any]:
    return {
        "family": "bonus_action_grant",
        "grants": [f"glossary.{action.lower()}"],
        "while_gate": None,
    }


@entry("classes.monk.monks_focus", "patient_defense")
def _patient_defense() -> list[dict[str, Any]]:
    body = section("classes.md", *MONK_FOCUS)
    (free,) = one(
        r"^\*\*_Patient Defense\._\*\* You can take the (Disengage) action as a Bonus "
        r"Action\. Alternatively, you can$",
        body,
    )
    n, a, b = one(
        r"^expend (\d+) Focus Point to take both the (Disengage) and the (Dodge) "
        r"actions as a Bonus Action\.$",
        body,
    )
    return [grant(free), package([a, b], 1, int(n))]


@entry("classes.monk.monks_focus", "step_of_the_wind")
def _step_of_the_wind() -> list[dict[str, Any]]:
    free, n, a, b = one(
        r"^\*\*_Step of the Wind\._\*\* You can take the (Dash) action as a Bonus "
        r"Action\. Alternatively, you can expend (\d+) Focus Point to take both the "
        r"(Disengage) and (Dash) actions as a Bonus Action, and your jump distance "
        r"is doubled for the turn\.$",
        section("classes.md", *MONK_FOCUS),
    )
    return [grant(free), package([a, b], 1, int(n), jump=True)]


@entry("classes.monk.uncanny_metabolism", "uncanny_metabolism")
def _metabolism_healing() -> list[dict[str, Any]]:
    die, cls = one(
        r"When you do so, roll your (Martial Arts) die, and regain a number of Hit "
        r"Points equal to your (Monk) level plus the number rolled\.$",
        section("classes.md", "## Monk", "#### Level 2: Uncanny Metabolism"),
    )
    return [
        {
            "dice": None,
            "die_from": ref(
                "classes.monk.martial_arts", die.lower().replace(" ", "_") + "_die"
            ),
            "family": "healing",
            "flat_amount": None,
            "plus_class_level": f"classes.{cls.lower()}",
            "restores_all_hit_points": False,
        }
    ]


@entry("classes.paladin.channel_divinity", "channel_divinity")
def _channel_dc() -> list[dict[str, Any]]:
    # The SRD Markdown prints this sentence after the Breaking Your Oath box
    # (:5599), but the accepted classes render binds it to Channel Divinity:
    # span 1fa2affa… [554,679) of its leaf; breaking_your_oath's own span ends
    # at 551 (Codex --dry, 30 Dec, codex-source-check.md).
    one(
        r"^> If a Channel Divinity effect requires a saving throw, the DC equals the "
        r"(spell save DC) from this class's Spellcasting feature\.$",
        section("classes.md", "## Paladin", "#### Level 3: Channel Divinity"),
    )
    (ability,) = one(
        r"^\*\*Spellcasting Ability\.\*\* (\w+) is your spellcasting ability for "
        r"your Paladin spells\.$",
        section("classes.md", "## Paladin", "#### Level 1: Spellcasting"),
    )
    base, plus = one(
        r"^\*\*Spell save DC\*\* = (\d+) \+ spellcasting ability modifier \+ "
        r"(Proficiency Bonus)$",
        lines("character-creation.md"),
    )
    assert plus
    return [{"dc": save_dc(base, ability), "family": "feature_save_dc"}]


@entry("classes.paladin.oath_of_devotion.sacred_weapon", "sacred_weapon")
def _sacred_weapon_ends() -> list[dict[str, Any]]:
    body = section("classes.md", *SACRED)
    mins, ability, minimum, dtype = one(
        r"For (\d+) minutes or until you use this feature again, you add your "
        r"(Charisma) modifier to attack rolls you make with that weapon \(minimum "
        r"bonus of \+(\d+)\), and each time you hit with it, you cause it to deal its "
        r"normal damage type or (Radiant) damage\.$",
        body,
    )
    one(
        r"^You can end this effect (early) \(no action required\)\. This effect also "
        r"ends if you aren't carrying the weapon\.$",
        body,
    )
    return [
        {
            "family": "effect_ends_on",
            "on": ["feature_used_again", "subject_ends_it", "weapon_not_carried"],
        },
        {
            "alternative_damage_type": dtype.lower(),
            "attack_bonus_ability": ability.lower(),
            "family": "imbued_weapon",
            "lasts": minutes(mins),
            "minimum_bonus": int(minimum),
        },
    ]


LANGUAGE_TABLES = [
    ref("character_creation.create_your_character", "standard_languages"),
    ref("character_creation.create_your_character", "rare_languages"),
]


@entry("classes.ranger.deft_explorer", "languages")
def _deft_languages() -> list[dict[str, Any]]:
    n, where = one(
        r"^_Languages\._ You know (two) languages of your choice from the (language "
        r"tables) in \"Character Creation\.\"$",
        section("classes.md", "## Ranger"),
    )
    assert where
    return [
        {
            "choose": WORD[n],
            "family": "language_grant",
            "from_tables": LANGUAGE_TABLES,
            "known": [],
        }
    ]


@entry("classes.rogue.thieves_cant", "thieves_cant")
def _thieves_cant() -> list[dict[str, Any]]:
    known, n = one(
        r"You know (Thieves' Cant) and (one) other language of your choice, which you "
        r"choose from the language tables in \"Character Creation\.\"$",
        section("classes.md", "## Rogue", "#### Level 1: Thieves' Cant"),
    )
    return [
        {
            "choose": WORD[n],
            "family": "language_grant",
            "from_tables": LANGUAGE_TABLES,
            "known": [known],
        }
    ]


HUNTERS_PREY = ("## Ranger", "#### Level 3: Hunter's Prey")


@entry("classes.ranger.hunter.hunters_prey", "hunters_prey")
def _hunters_prey() -> list[dict[str, Any]]:
    body = section("classes.md", *HUNTERS_PREY)
    short, long_ = one(
        r"^You gain one of the following feature options of your choice\. Whenever "
        r"you finish a (Short) or (Long) Rest, you can replace the chosen option with "
        r"the other one\.$",
        body,
    )
    names = [m[1] for x in body if (m := re.match(r"^_([^.]+)\._ ", x))]
    return [
        {
            "family": "feature_option_selection",
            "options": [n.lower().replace(" ", "_") for n in names],
            "replace_on_finishing": [REST[short], REST[long_]],
        }
    ]


@entry("classes.ranger.hunter.hunters_prey", "colossus_slayer")
def _colossus_slayer() -> list[dict[str, Any]]:
    n, die = one(
        r"When you hit a creature with a weapon, the weapon deals an extra (\d+)(d\d+) "
        r"damage to the target if it's missing any of its Hit Points\. You can deal "
        r"this extra damage only once per turn\.$",
        section("classes.md", *HUNTERS_PREY),
    )
    return [
        {
            "dice": dice(n, die),
            "family": "weapon_hit_extra_damage",
            "once_per_turn": True,
            "target_missing_hit_points": True,
        }
    ]


@entry("classes.ranger.hunter.hunters_prey", "horde_breaker")
def _horde_breaker() -> list[dict[str, Any]]:
    (feet,) = one(
        r"^_Horde Breaker\._ Once on each of your turns when you make an attack with "
        r"a weapon, you can make another attack with the same weapon against a "
        r"different creature that is within (\d+) feet of the original target, that "
        r"is within the weapon's range, and that you haven't attacked this turn\.$",
        section("classes.md", *HUNTERS_PREY),
    )
    return [
        {
            "family": "follow_up_attack",
            "once_on_each_own_turn": True,
            "same_weapon": True,
            "target_not_attacked_this_turn": True,
            "within_ft_of_original_target": int(feet),
            "within_weapon_range": True,
        }
    ]


@entry("classes.rogue.cunning_strike", "cunning_strike")
def _die_cost_rule() -> list[dict[str, Any]]:
    (source,) = one(
        r"Each effect has a die cost, which is the number of (Sneak Attack) damage "
        r"dice you must forgo to add the effect\. You remove the die before rolling, "
        r"and the effect occurs immediately after the attack's damage is dealt\.",
        section("classes.md", *CUNNING),
    )
    slug = source.lower().replace(" ", "_")
    return [
        {
            "effect_after_damage_dealt": True,
            "family": "die_cost_rule",
            "forgone_from": ref(f"classes.rogue.{slug}", slug),
            "removed_before_rolling": True,
        }
    ]


@entry("classes.rogue.cunning_strike", "poison_cost_1d6")
def _poisoners_kit() -> list[dict[str, Any]]:
    (item,) = one(
        r"^To use this effect, you must have a (Poisoner's Kit) on your person\.$",
        section("classes.md", *CUNNING),
    )
    slug = re.sub(r"[^a-z]+", "_", item.lower().replace("'", ""))
    return [
        {
            "family": "item_possession_requirement",
            "item": ref(f"equipment.tools.{slug}", slug),
        }
    ]


FAST_HANDS = ("## Rogue", "#### Level 3: Fast Hands")


@entry("classes.rogue.thief.fast_hands", "fast_hands")
def _fast_hands_choice() -> list[dict[str, Any]]:
    body = section("classes.md", *FAST_HANDS)
    (cost,) = one(r"^As a (Bonus Action), you can do one of the following\.$", body)
    names = [m[1] for x in body if (m := re.match(r"^_([^.]+)\._ ", x))]
    return [
        economy(cost),
        {
            "family": "effect_option_choice",
            "options": [n.lower().replace(" ", "_") for n in names],
        },
    ]


@entry("classes.rogue.thief.fast_hands", "sleight_of_hand")
def _fast_hands_sleight() -> list[dict[str, Any]]:
    ability, skill, lock, trap, tool, pocket = one(
        r"^_Sleight of Hand\._ Make a (Dexterity) \((Sleight of Hand)\) check to "
        r"(pick a lock) or (disarm a trap) with (Thieves' Tools) or to (pick a "
        r"pocket)\.$",
        section("classes.md", *FAST_HANDS),
    )
    slug = re.sub(r"[^a-z]+", "_", tool.lower().replace("'", ""))
    return [
        {
            "ability": ability.lower(),
            "family": "skill_check_use",
            "skill": skill.lower().replace(" ", "_"),
            "tool": ref(f"equipment.tools.{slug}", slug),
            "uses": [
                u.replace(" a ", "_a_").replace(" ", "_") for u in (lock, trap, pocket)
            ],
        }
    ]


FEATS = "feats.md"


def feat_rule(record: str, comp: str, sentence: str, rule: str) -> Entry:
    def fn() -> list[dict[str, Any]]:
        one(sentence, lines(FEATS))
        return [{"family": "feat_rule", "rule": rule}]

    return (record, comp, fn)


ENTRIES += [
    feat_rule(
        "feats.alert",
        "initiative_proficiency",
        r"^_Initiative Proficiency\._ When you roll Initiative, you can (add) your "
        r"Proficiency Bonus to the roll\.$",
        "initiative_add_proficiency_bonus",
    ),
    feat_rule(
        "feats.alert",
        "initiative_swap",
        r"^_Initiative Swap\._ Immediately after you roll Initiative, you can (swap) "
        r"your Initiative with the Initiative of one willing ally in the same combat\. "
        r"You can't make this swap if you or the ally has the Incapacitated "
        r"condition\.$",
        "initiative_swap_with_willing_ally",
    ),
    feat_rule(
        "feats.savage_attacker",
        "savage_attacker",
        r"Once per turn when you hit a target with a weapon, you can roll the "
        r"weapon's damage dice (twice) and use either roll against the target\.$",
        "weapon_damage_dice_twice_once_per_turn",
    ),
    feat_rule(
        "feats.grappler",
        "punch_and_grab",
        r"^_Punch and Grab\._ When you hit a creature with an Unarmed Strike as part "
        r"of the Attack action on your turn, you can use (both) the Damage and the "
        r"Grapple option\. You can use this benefit only once per turn\.$",
        "unarmed_strike_damage_and_grapple_once_per_turn",
    ),
    feat_rule(
        "feats.grappler",
        "attack_advantage",
        r"^_Attack Advantage\._ You have (Advantage) on attack rolls against a "
        r"creature Grappled by you\.$",
        "advantage_against_creature_grappled_by_you",
    ),
    feat_rule(
        "feats.grappler",
        "fast_wrestler",
        r"^_Fast Wrestler\._ You don't have to spend (extra movement) to move a "
        r"creature Grappled by you if the creature is your size or smaller\.$",
        "no_extra_movement_moving_grappled_size_or_smaller",
    ),
]


GLOSSARY = "rules-glossary.md"


def ends_on(head: str, sentence: str, on: list[str]) -> Callable[[], Any]:
    def fn() -> list[dict[str, Any]]:
        one(sentence, section(GLOSSARY, head))
        return [{"family": "effect_ends_on", "on": on}]

    return fn


ENTRIES += [
    (
        "glossary.dodge",
        "benefits_lost",
        ends_on(
            "#### Dodge [Action]",
            r"^You lose these benefits if you have the (Incapacitated) condition or if "
            r"your (Speed is 0)\.$",
            ["has_incapacitated_condition", "speed_is_zero"],
        ),
    ),
    (
        "glossary.hide",
        "stop_hiding",
        ends_on(
            "#### Hide [Action]",
            r"^You stop being hidden immediately after any of the following occurs: "
            r"you (make a sound louder than a whisper), an enemy (finds you), you "
            r"(make an attack roll), or you (cast a spell with a Verbal component)\.$",
            [
                "makes_sound_louder_than_whisper",
                "found_by_enemy",
                "makes_attack_roll",
                "casts_spell_with_verbal_component",
            ],
        ),
    ),
]


def improvised(comp: str, sentence: str, rule: str) -> Entry:
    def fn() -> list[dict[str, Any]]:
        found = one(sentence, section(GLOSSARY, "#### Improvised Weapons"))
        out: dict[str, Any] = {
            "damage": None,
            "family": "improvised_weapon",
            "long_range_ft": None,
            "normal_range_ft": None,
            "rule": rule,
        }
        if comp == "damage":
            out["damage"] = dice(found[0], found[1])
        if comp == "range":
            out["normal_range_ft"], out["long_range_ft"] = map(int, found)
        return [out]

    return ("glossary.improvised_weapons", comp, fn)


ENTRIES += [
    improvised(
        "improvised_weapons",
        r"if you use a (Ranged) weapon to make a melee attack or throw a Melee weapon "
        r"that lacks the Thrown property, the weapon counts as an improvised weapon\.",
        "misused_weapon_counts_as_improvised",
    ),
    improvised(
        "proficiency",
        r"^_Proficiency\._ (Don't) add your Proficiency Bonus to attack rolls with an "
        r"improvised weapon\.$",
        "no_proficiency_bonus",
    ),
    improvised(
        "damage",
        r"^_Damage\._ On a hit, the weapon deals (\d+)(d\d+) damage of a type the GM "
        r"thinks is appropriate for the object\.$",
        "damage_of_gm_chosen_type",
    ),
    improvised(
        "range",
        r"^_Range\._ If you throw the weapon, it has a normal range of (\d+) feet and "
        r"a long range of (\d+) feet\.$",
        "thrown_range",
    ),
]


def gm_check(head: str, sentence: str) -> Callable[[], Any]:
    def fn() -> list[dict[str, Any]]:
        (ability,) = one(sentence, section(GLOSSARY, head))
        return [
            {
                "ability": ability.lower(),
                "context": "ability_check",
                "dc_kind": "gamemaster_set",
                "dc_value": None,
                "family": "ability_check",
            }
        ]

    return fn


ENTRIES += [
    (
        "glossary.search",
        "search_check",
        gm_check(
            "#### Search [Action]",
            r"^When you take the Search action, you make a (Wisdom) check to discern "
            r"something that isn't obvious\.",
        ),
    ),
    (
        "glossary.study",
        "study_check",
        gm_check(
            "#### Study [Action]",
            r"^When you take the Study action, you make an (Intelligence) check to "
            r"study your memory,",
        ),
    ),
]


def fraction(text: str) -> dict[str, int]:
    """ "7.5", "1/2", "58½" -> a reduced numerator/denominator."""
    value = Fraction(text.replace("½", ".5").replace(",", ""))
    return {"denominator": value.denominator, "numerator": value.numerator}


def table_rows(file: str, title: str, heads: list[str]) -> list[list[str]]:
    text = lines(file)
    (start,) = [i for i, x in enumerate(text) if x.strip() == f"**{title}**"]
    end = next(i for i in range(start, len(text)) if text[i].strip() == "</table>")
    body = "\n".join(text[start:end])
    assert re.findall(r"<th>(.*?)</th>", body) == heads, title
    rows = [
        re.findall(r"<td>(.*?)</td>", r)
        for r in re.findall(r"<tr>(.*?)</tr>", body, flags=re.S)
    ]
    return [r for r in rows if r]


@entry("glossary.carrying_capacity", "carrying_capacity")
def _carrying() -> list[dict[str, Any]]:
    one(
        r"^Your size and Strength score determine the maximum weight in pounds that "
        r"you can carry, as shown in the (Carrying Capacity) table\. The table also "
        r"shows the maximum weight you can drag, lift, or push\.$",
        section(GLOSSARY, "#### Carrying Capacity"),
    )
    rows = []
    for size, carry, drag in table_rows(
        GLOSSARY, "Carrying Capacity", ["Creature Size", "Carry", "Drag/Lift/Push"]
    ):
        c = re.fullmatch(r"Str\. × ([\d.]+) lb\.", carry)
        d = re.fullmatch(r"Str\. × ([\d.]+) lb\.", drag)
        assert c and d, (carry, drag)
        rows.append(
            {
                "carry_lb_per_strength": fraction(c[1]),
                "drag_lb_per_strength": fraction(d[1]),
                "sizes": [s.lower() for s in size.split("/")],
            }
        )
    return [{"family": "carrying_capacity", "rows": rows}]


@entry("glossary.carrying_capacity", "dragging_lifting_pushing")
def _over_carry() -> list[dict[str, Any]]:
    (feet,) = one(
        r"^While dragging, lifting, or pushing weight in excess of the maximum weight "
        r"you can carry, your Speed can be no more than (\d+) feet\.$",
        section(GLOSSARY, "#### Carrying Capacity"),
    )
    return [{"family": "over_carry_speed_limit", "speed_max_ft": int(feet)}]


EQUIP = "equipment.md"


@entry("equipment.coins", "coin_values")
def _coin_values() -> list[dict[str, Any]]:
    one(r"The (Coin Values) table lists coins and how much they're worth", lines(EQUIP))
    rows = []
    for coin, value in table_rows(EQUIP, "Coin Values", ["Coin", "Value in GP"]):
        m = re.fullmatch(r"\w+ Piece \((\w\w)\)", coin)
        assert m, coin
        rows.append({"coin": m[1].lower(), "value_gp": fraction(value)})
    return [{"family": "coin_values", "rows": rows}]


@entry("equipment.coins", "coin_weight")
def _coin_weight() -> list[dict[str, Any]]:
    (n,) = one(
        r"^A coin weighs about a third of an ounce, so (fifty) coins weigh a pound\.$",
        lines(EQUIP),
    )
    return [{"coins_per_pound": {"fifty": 50}[n], "family": "coin_weight"}]


def gear_component(
    item: str, gear: str = "equipment.adventuring_gear"
) -> dict[str, str] | None:
    """The accepted C27 component a catalogue row names, or None when C27
    holds none (the Spell Scrolls). Each table is one chapter's, so only that
    chapter's components ("Ammunition" is also a weapons record)."""
    equipment_ref("Lamp")  # fills _EQUIPMENT
    slug = re.sub(r"[^a-z0-9]+", "_", item.lower().replace("'", "")).strip("_")
    hits = sorted(
        (r, k) for r, k in _EQUIPMENT if k == slug and r in (gear, f"{gear}.{slug}")
    )
    if not hits:
        assert item.startswith("Spell Scroll ("), item
        return None
    assert len(hits) == 1, (item, hits)
    return ref(*hits[0])


@entry("equipment.adventuring_gear", "adventuring_gear_table")
def _gear_catalogue() -> list[dict[str, Any]]:
    one(r"^The (Adventuring Gear) table in this section includes gear", lines(EQUIP))
    rows = [
        catalogue_row(item, weight, cost, gear_component(item))
        for item, weight, cost in table_rows(
            EQUIP, "Adventuring Gear", ["Item", "Weight", "Cost"]
        )
    ]
    return [{"family": "gear_catalogue", "rows": rows}]


def catalogue_row(
    item: str,
    weight: str,
    cost: str,
    component: dict[str, str] | None,
    *,
    amount: int | None = None,
    variant: str | None = None,
) -> dict[str, Any]:
    """One printed catalogue row. "—" is no weight; "Varies" varies."""
    w = re.fullmatch(r"([\d/½]+) lb\.( \(full\))?", weight)
    c = re.fullmatch(r"([\d,]+) (GP|SP|CP)", cost)
    assert w or weight in ("—", "Varies"), weight
    assert c or cost == "Varies", cost
    return {
        "amount": amount,
        "component": component,
        "cost": (
            {"amount": int(c[1].replace(",", "")), "currency": c[2].lower()}
            if c
            else None
        ),
        "cost_varies": cost == "Varies",
        "item": item,
        "variant": variant,
        "weight_lb": fraction(w[1]) if w else None,
        "weight_varies": weight == "Varies",
        "weight_when_full": bool(w and w[2]),
    }


@entry("equipment.weapons", "weapons_table")
def _weapons_catalogue() -> list[dict[str, Any]]:
    one(
        r"^The (Weapons) table in this section shows the game's main weapons\. The "
        r"table lists the cost and weight of each weapon",
        lines(EQUIP),
    )
    heads = ["Name", "Damage", "Properties", "Mastery", "Weight", "Cost"]
    rows = [
        catalogue_row(r[0], r[4], r[5], gear_component(r[0], "equipment.weapons"))
        for r in table_rows(EQUIP, "Weapons", heads)
    ]
    return [{"family": "gear_catalogue", "rows": rows}]


@entry("equipment.armor", "armor_table")
def _armor_catalogue() -> list[dict[str, Any]]:
    one(
        r"^The (Armor) table lists the game's main armor\. The table includes the cost "
        r"and weight of armor",
        lines(EQUIP),
    )
    heads = ["Armor", "Armor Class (AC)", "Strength", "Stealth", "Weight", "Cost"]
    rows = [
        catalogue_row(r[0], r[4], r[5], gear_component(r[0], "equipment.armor"))
        for r in table_rows(EQUIP, "Armor", heads)
    ]
    return [{"family": "gear_catalogue", "rows": rows}]


@entry("equipment.adventuring_gear", "ammunition")
def _ammunition_catalogue() -> list[dict[str, Any]]:
    one(
        r"The (Ammunition) table lists the different types and the amount you get "
        r"when you buy them\.",
        lines(EQUIP),
    )
    heads = ["Type", "Amount", "Storage", "Weight", "Cost"]
    rows = [
        catalogue_row(kind, weight, cost, gear_component(kind), amount=int(n))
        for kind, n, _, weight, cost in table_rows(EQUIP, "Ammunition", heads)
    ]
    return [{"family": "gear_catalogue", "rows": rows}]


@entry("equipment.tools", "tools")
def _tools_catalogue() -> list[dict[str, Any]]:
    body = section(EQUIP, "## Tools")
    one(r"A tool's description includes the tool's (cost and weight)", body)
    rows = []
    for i, line in enumerate(body):
        m = re.fullmatch(r"\*\*(.+) \((\d+ [GSC]P|Varies)\)\*\*", line)
        if not m:
            continue
        name, cost = m.groups()
        (weight,) = one(r"^\*\*Ability:\*\* \w+ \*\*Weight:\*\* (.+)$", body[i : i + 3])
        tool = gear_component(name, "equipment.tools")
        rows.append(catalogue_row(name, weight, cost, tool))
        if cost != "Varies":
            continue
        (variants,) = one(r"^\*\*Variants:\*\* (.+)$", body[i : i + 5])
        for v in re.findall(r"([^,(]+?) \(([^)]+)\)(?:, |$)", variants):
            vname, (vcost, *vweight) = v[0], v[1].split(", ")
            slug = re.sub(r"[^a-z0-9]+", "_", vname.lower()).strip("_")
            weight = vweight[0] if vweight else "—"  # a Gaming Set variant: none
            rows.append(catalogue_row(name, weight, vcost, tool, variant=slug))
    return [{"family": "gear_catalogue", "rows": rows}]


@entry("equipment.armor.category", "category")
def _armor_don_doff() -> list[dict[str, Any]]:
    one(
        r"The category determines how long it takes to don or doff the armor (\(as "
        r"shown in the table\))\.$",
        lines(EQUIP),
    )
    groups = re.findall(
        r'<th colspan="6"><em>(.+?)</em></th>', "\n".join(section_of_armor_table())
    )
    rows, shield = [], None
    for g in groups:
        if m := re.fullmatch(
            r"(Light|Medium|Heavy) Armor \((\d+) Minutes? to Don or Doff\)", g
        ):
            rows.append(
                {
                    "category": m[1].lower(),
                    "doff_minutes": int(m[2]),
                    "don_minutes": int(m[2]),
                }
            )
        elif m := re.fullmatch(
            r"(Light|Medium|Heavy) Armor \((\d+) Minutes? to Don and (\d+) Minutes? "
            r"to Doff\)",
            g,
        ):
            rows.append(
                {
                    "category": m[1].lower(),
                    "doff_minutes": int(m[3]),
                    "don_minutes": int(m[2]),
                }
            )
        else:
            s = re.fullmatch(r"Shield \((Utilize) Action to Don or Doff\)", g)
            assert s and shield is None, g
            shield = f"glossary.{s[1].lower()}"
    assert [r["category"] for r in rows] == ["light", "medium", "heavy"], rows
    return [{"family": "armor_don_doff", "rows": rows, "shield_action": shield}]


def section_of_armor_table() -> list[str]:
    text = lines(EQUIP)
    (start,) = [i for i, x in enumerate(text) if x.strip() == "**Armor**"]
    end = next(i for i in range(start, len(text)) if text[i].strip() == "</table>")
    return text[start:end]


def item_section(head: str) -> list[str]:
    return section(EQUIP, f"#### {head}")


@entry("equipment.adventuring_gear", "lantern_hooded")
def _hood() -> list[dict[str, Any]]:
    cost, feet = one(
        r"As a (Bonus Action), you can lower the hood, reducing the light to Dim "
        r"Light in a (\d+)-foot radius, or raise it again\.$",
        item_section("Lantern, Hooded"),
    )
    return [{"cost": COST[cost], "dim_radius_ft": int(feet), "family": "light_mode"}]


def lanterns() -> list[str]:
    return [
        m[1] for x in lines(EQUIP) if (m := re.match(r"^#### (Lantern, \w+) \(", x))
    ]


DEX_DC = r"\(DC (\d+) plus your (Dexterity) modifier and Proficiency Bonus\)"


@entry("equipment.adventuring_gear", "oil")
def _oil() -> list[dict[str, Any]]:
    body = item_section("Oil")
    feet, save, base, ability, mins, extra = one(
        r"^_Dousing a Creature or an Object\._ When you take the Attack action, you "
        r"can replace one of your attacks with throwing an Oil flask\. Target one "
        r"creature or object within (\d+) feet of yourself\. The target must succeed "
        rf"on a (Dexterity) saving throw {DEX_DC} or be covered in oil\. If the target "
        r"takes Fire damage before the oil dries \(after (\d+) minute\), the target "
        r"takes an extra (\d+) Fire damage from burning oil\.$",
        body,
    )
    action, square, within, rounds, burn, dtype = one(
        r"^_Dousing a Space\._ You can take the (Utilize) action to pour an Oil flask "
        r"on level ground to cover a (\d+)-foot-square area within (\d+) feet of "
        r"yourself\. If lit, the oil burns until the end of the turn (\d+) rounds "
        r"from when the oil was lit \(or 12 seconds\) and deals (\d+) (Fire) damage "
        r"to any creature that enters the area or ends its turn there\. A creature "
        r"can take this damage only once per turn\.$",
        body,
    )
    hours, put_out = one(
        r"^_Fuel\._ Oil serves as fuel for Lamps and Lanterns\. Once lit, a flask of "
        r"Oil burns for (\d+) hours in a Lamp or Lantern\. That duration doesn't need "
        r"to be consecutive; you can extinguish the burning Oil \(as a (Utilize) "
        r"action\) and rekindle it again until it has burned for a total of 6 hours\.$",
        body,
    )
    return [
        {
            "coating": {
                "dries_after_minutes": int(mins),
                "extra_fire_damage": int(extra),
            },
            "damage": None,
            "damage_type": None,
            "dc": save_dc(base, ability),
            "family": "thrown_item_save",
            "must_see_target": False,
            "objects_too": True,
            "only_creature_types": [],
            "range_ft": int(feet),
            "save_ability": save.lower(),
            "starts_burning": None,
        },
        {
            "action": f"glossary.{action.lower()}",
            "burns_rounds": int(rounds),
            "damage": int(burn),
            "damage_type": dtype.lower(),
            "family": "burning_area",
            "once_per_turn": True,
            "square_ft": int(square),
            "within_ft": int(within),
        },
        {
            "burns_hours": int(hours),
            "cumulative": True,
            "extinguish_action": f"glossary.{put_out.lower()}",
            "family": "fuel_duration",
            # "Lamps and Lanterns": the Lamp and every Lantern item.
            "in_any_of": sorted(
                (equipment_ref(n) for n in ["Lamp", *lanterns()]),
                key=lambda r: r["component_key"],
            ),
        },
    ]


@entry("equipment.adventuring_gear.holy_water", "holy_water")
def _holy_water() -> list[dict[str, Any]]:
    feet, save, base, ability, n, die, dtype, a, b = one(
        r"^When you take the Attack action, you can replace one of your attacks with "
        r"throwing a flask of Holy Water\. Target one creature you can see within "
        rf"(\d+) feet of yourself\. The target must succeed on a (Dexterity) saving "
        rf"throw {DEX_DC} or take (\d+)(d\d+) (Radiant) damage if it is a (Fiend) or "
        r"an (Undead)\.$",
        item_section("Holy Water"),
    )
    return [
        {
            "coating": None,
            "damage": dice(n, die),
            "damage_type": dtype.lower(),
            "dc": save_dc(base, ability),
            "family": "thrown_item_save",
            "must_see_target": True,
            "objects_too": False,
            "only_creature_types": [a.lower(), b.lower()],
            "range_ft": int(feet),
            "save_ability": save.lower(),
            "starts_burning": None,
        }
    ]


def burning_damage() -> dict[str, str]:
    """C27's Burning hazard component holding its damage (the one "start
    burning (see "Rules Glossary")" names)."""
    rep = json.loads(C27.read_bytes())["representation"]
    (hit,) = [
        (x["record_key"], x["semantic_key"])
        for x in rep["components"]
        if x["record_key"] == "glossary.burning"
        and any(f["family"] == "damage" for f in x["facts"])
    ]
    one(
        r"^A (burning) creature or object takes 1d4 Fire damage at the start of each "
        r"of its turns\.",
        section(GLOSSARY, "#### Burning"),
    )
    return ref(*hit)


def _thrown(head: str, vessel: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        feet, save, base, ability, n, die, dtype, burning = one(
            r"^When you take the Attack action, you can replace one of your attacks "
            rf"with throwing a {vessel} of {re.escape(head)}\. Target one creature or "
            r"object you can see within (\d+) feet of yourself\. The target must "
            rf"succeed on a (Dexterity) saving throw {DEX_DC} or take (\d+)(d\d+) "
            r'(\w+) damage( and start burning \(see "Rules Glossary"\))?\.$',
            item_section(head),
        )
        return [
            {
                "coating": None,
                "damage": dice(n, die),
                "damage_type": dtype.lower(),
                "dc": save_dc(base, ability),
                "family": "thrown_item_save",
                "must_see_target": True,
                "objects_too": True,
                "only_creature_types": [],
                "range_ft": int(feet),
                "save_ability": save.lower(),
                "starts_burning": burning_damage() if burning else None,
            }
        ]

    return fn


ENTRIES.append(("@Acid", "", _thrown("Acid", "vial")))
ENTRIES.append(("@Alchemist's Fire", "", _thrown("Alchemist's Fire", "flask")))


@entry("@Net", "")
def _net() -> list[dict[str, Any]]:
    body = item_section("Net")
    feet, save, base, ability, condition, size = one(
        r"^When you take the Attack action, you can replace one of your attacks with "
        r"throwing a Net\. Target a creature you can see within (\d+) feet of "
        rf"yourself\. The target must succeed on a (Dexterity) saving throw {DEX_DC} "
        r"or have the (Restrained) condition until it escapes\. The target succeeds "
        r"automatically if it is (Huge) or larger\.$",
        body,
    )
    within, cost, dc, check, skill, ac, hp, *immune = one(
        r"^To escape, the target or a creature within (\d+) feet of it must take an "
        r"(action) to make a DC (\d+) (Strength) \((Athletics)\) check, freeing the "
        r"Restrained creature on a success\. Destroying the Net \(AC (\d+); (\d+) HP; "
        r"Immunity to (Bludgeoning), (Poison), and (Psychic) damage\) also frees the "
        r"target, ending the effect\.$",
        body,
    )
    return [
        {
            "auto_success_min_size": size.lower(),
            "condition": condition.lower(),
            "dc": save_dc(base, ability),
            "escape_check": skill_check(check, skill),
            "escape_cost": COST[cost],
            "escape_dc": int(dc),
            "escape_helper_within_ft": int(within),
            "family": "thrown_restraint",
            "must_see_target": True,
            "object_ac": int(ac),
            "object_hit_points": int(hp),
            "object_immunities": sorted(x.lower() for x in immune),
            "range_ft": int(feet),
            "save_ability": save.lower(),
        }
    ]


@entry("@Map", "")
def _map() -> list[dict[str, Any]]:
    bonus, ability, skill = one(
        r"^If you consult an accurate Map, you gain a \+(\d+) bonus to (Wisdom) "
        r"\((Survival)\) checks you make to find your way in the place represented "
        r"on it\.$",
        item_section("Map"),
    )
    return [
        {
            "ability": ability.lower(),
            "bonus": int(bonus),
            "family": "item_check_bonus",
            "skills": [skill.lower()],
        }
    ]


def pack_item(part: str) -> dict[str, Any]:
    """ "7 flasks of Oil", "10 Candles", "2 Map or Scroll Cases", "Ink"."""
    m = re.fullmatch(r"(?:(\d+) (?:(?:flasks|days|sheets) of (.+)|(.+))|(.+))", part)
    assert m, part
    qty = int(m[1] or 1)
    name, plural = (m[2], False) if m[2] else (m[3], True) if m[3] else (m[4], False)
    try:
        item = equipment_ref(name, plural)
    except AssertionError:
        # "Map or Scroll Cases" is the item "Case, Map or Scroll".
        *rest, last = name.split(" ")
        item = equipment_ref(f"{last.removesuffix('s')}, {' '.join(rest)}")
    return {"component": item, "quantity": qty}


def _pack(head: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        (items,) = one(
            rf"^An? {re.escape(head)} contains the following items: (.+)\.$",
            item_section(head),
        )
        parts = [p.removeprefix("and ") for p in items.split(", ")]
        return [{"contents": [pack_item(p) for p in parts], "family": "pack_contents"}]

    return fn


for _pack_head in [
    m[1] for x in lines(EQUIP) if (m := re.match(r"^#### (\w+'s Pack) \(", x))
]:
    ENTRIES.append((f"@{_pack_head}", "", _pack(_pack_head)))


@entry("character_origins.dragonborn", "breath_weapon")
def _breath_magical() -> list[dict[str, Any]]:
    one(
        r"^An effect is magical if it is created by a spell, a magic item, or a "
        r"phenomenon that a rule (labels as magical)\.$",
        section(GLOSSARY, "#### Magical Effect"),
    )
    one(
        r"you can replace one of your attacks with an exhalation of (magical) energy",
        section(ORIGINS, "#### Dragonborn"),
    )
    # The exhalation is the Breath Weapon's own area attack (re-parsed above).
    (family,) = [
        f["family"] for f in _breath_weapon() if f["family"] == "area_save_attack"
    ]
    return [{"family": "magical_effect", "of_family": family}]


@entry("equipment.adventuring_gear", "tinderbox")
def _tinderbox() -> list[dict[str, Any]]:
    cost, mins = one(
        r"Using it to light a Candle, Lamp, Lantern, or Torch.or anything else with "
        r"exposed fuel.takes a (Bonus Action)\. Lighting any other fire takes (\d+) "
        r"minute\.$",
        item_section("Tinderbox"),
    )
    return [
        {
            "exposed_fuel_cost": COST[cost],
            "family": "kindling",
            "other_fire_minutes": int(mins),
        }
    ]


@entry("equipment.adventuring_gear.bell", "bell")
def _bell() -> list[dict[str, Any]]:
    action, feet = one(
        r"^When rung as a (Utilize) action, a Bell produces a sound that can be heard "
        r"up to (\d+) feet away\.$",
        item_section("Bell"),
    )
    return [
        {
            "action": f"glossary.{action.lower()}",
            "family": "sound",
            "heard_within_ft": int(feet),
        }
    ]


@entry("equipment.adventuring_gear.book", "book")
def _book() -> list[dict[str, Any]]:
    bonus, ability, skills = one(
        r"you gain a \+(\d+) bonus to (Intelligence) \(([^)]+)\) checks you make "
        r"about that topic\.$",
        item_section("Book"),
    )
    return [
        {
            "ability": ability.lower(),
            "bonus": int(bonus),
            "family": "item_check_bonus",
            "skills": [s.lower() for s in re.split(r", (?:or )?", skills)],
        }
    ]


@entry("equipment.adventuring_gear.potion_of_healing", "potion_of_healing")
def _potion_administer() -> list[dict[str, Any]]:
    (feet,) = one(
        r"As a Bonus Action, you can drink it or administer it to another creature "
        r"within (\d+) feet of yourself\.",
        item_section("Potion of Healing"),
    )
    return [{"family": "item_administer", "within_ft": int(feet)}]


def skill_check(ability: str, skill: str) -> dict[str, str]:
    return {
        "ability": ability.lower(),
        "actor": "subject",
        "context": "ability_check",
        "skill": skill.lower().replace(" ", "_"),
    }


@entry("equipment.adventuring_gear.rope", "rope")
def _rope() -> list[dict[str, Any]]:
    body = item_section("Rope")
    action, dc, ability, skill, dc2, ability2, skill2 = one(
        r"^As a (Utilize) action, you can tie a knot with Rope if you succeed on a DC "
        r"(\d+) (Dexterity) \((Sleight of Hand)\) check\. The Rope can be burst with a "
        r"successful DC (\d+) (Strength) \((Athletics)\) check\.$",
        body,
    )
    a, b, c, legs, dc3, ability3, skill3, cost = one(
        r"^You can bind an unwilling creature with the Rope only if the creature has "
        r"the (Grappled), (Incapacitated), or (Restrained) condition\. If the "
        r"creature's legs are bound, the creature has the (Restrained) condition until "
        r"it escapes\. Escaping the Rope requires the creature to make a successful DC "
        r"(\d+) (Dexterity) \((Acrobatics)\) check as an (action)\.$",
        body,
    )
    return [
        {
            "action": f"glossary.{action.lower()}",
            "check": skill_check(ability, skill),
            "dc": int(dc),
            "family": "item_check",
            "use": "tie_knot",
        },
        {
            "action": None,
            "check": skill_check(ability2, skill2),
            "dc": int(dc2),
            "family": "item_check",
            "use": "burst",
        },
        {
            "escape_check": skill_check(ability3, skill3),
            "escape_cost": COST[cost],
            "escape_dc": int(dc3),
            "family": "binding",
            "legs_bound_condition": legs.lower(),
            "target_must_have_any_of": [a.lower(), b.lower(), c.lower()],
        },
    ]


@entry("equipment.adventuring_gear.torch", "torch")
def _torch_weapon() -> list[dict[str, Any]]:
    category, range_, damage, dtype = one(
        r"When you take the Attack action, you can attack with the Torch, using it as "
        r"a (Simple) (Melee) weapon\. On a hit, the target takes (\d+) (Fire) "
        r"damage\.$",
        item_section("Torch"),
    )
    return [
        {
            "category": category.lower(),
            "damage_type": dtype.lower(),
            "family": "item_weapon_use",
            "on_hit_damage": int(damage),
            "range_class": range_.lower(),
        }
    ]


# --- Increment 12: one printed rule per gear item (gear_rule) ----------------

NUMBER = {"one": 1, "three": 3, "four": 4, "ten": 10}
#: Schema 40's CapacityUnit order (pound, cubic_foot, gallon, pint): a
#: capacity is listed in it, not in printed order (the Barrel prints gallons
#: first).
UNITS = {
    "pound": "pound",
    "cubic foot": "cubic_foot",
    "gallon": "gallon",
    "pint": "pint",
}


def gear_rule(rule: str, **fields: Any) -> dict[str, Any]:
    """A gear_rule: the rule's own printed fields; every other field unset."""
    unset: dict[str, Any] = {
        k: None
        for k in [
            "action",
            "ammunition",
            "check",
            "condition",
            "cost",
            "count",
            "damage_type",
            "dc",
            "dice",
            "holds_item",
            "lasts",
            "lift_multiplier",
            "max_fall_ft",
            "max_move_ft",
            "requires_item",
            "undo_cost",
            "weapons",
            "within_ft",
        ]
    }
    unset |= {"capacity": [], "for_rules": [], "on_damage_types": []}
    unset |= {"capacity_alternatives": False, "ends_when_damage_dealt": False}
    assert set(fields) <= set(unset), fields
    return {**unset, **fields, "family": "gear_rule", "rule": rule}


def capacity(text: str) -> dict[str, Any]:
    """ "30 pounds", "one-fifth of a cubic foot", "1½ pints", "4 cubic feet of
    dry goods" -> {amount, per, unit} in lowest terms."""
    m = re.fullmatch(
        r"(one-fifth of a|[\d½]+) (pound|cubic foot|cubic feet|gallon|pint)s?"
        r"(?: of (?:liquid|dry goods))?",
        text,
    )
    assert m, text
    value = (
        Fraction(1, 5)
        if m[1] == "one-fifth of a"
        else Fraction(m[1].replace("½", ".5"))
    )
    return {
        "amount": value.numerator,
        "per": value.denominator,
        "unit": UNITS[m[2].replace("feet", "foot")],
    }


def _container(head: str, name: str) -> Callable[[], list[dict[str, Any]]]:
    def fn() -> list[dict[str, Any]]:
        (text,) = one(
            rf"^An? {re.escape(name)} holds up to (.+?)\.(?: |$)", item_section(head)
        )
        either = " or up to " in text
        parts = text.split(" or up to " if either else " within ")
        caps = sorted(
            map(capacity, parts), key=lambda c: list(UNITS.values()).index(c["unit"])
        )
        fields: dict[str, Any] = {"capacity": caps}
        if either:
            fields["capacity_alternatives"] = True
        return [gear_rule("container_capacity", **fields)]

    return fn


for _head, _name in [
    ("Backpack", "Backpack"),
    ("Barrel", "Barrel"),
    ("Basket", "Basket"),
    ("Bottle, Glass", "Glass Bottle"),
    ("Jug", "Jug"),
    ("Pouch", "Pouch"),
    ("Sack", "Sack"),
]:
    ENTRIES.append((f"@{_head}", "", _container(_head, _name)))


@entry("@Antitoxin", "")
def _antitoxin() -> list[dict[str, Any]]:
    cost, condition, n, unit = one(
        r"^As a (Bonus Action), you can drink a vial of Antitoxin to gain Advantage "
        r"on saving throws to avoid or end the (Poisoned) condition for (\d+) "
        r"(hour)\.$",
        item_section("Antitoxin"),
    )
    return [
        gear_rule(
            "drink_for_condition_save_advantage",
            condition=condition.lower(),
            cost=COST[cost],
            lasts={"amount": int(n), "or_until": None, "unit": unit},
        )
    ]


@entry("@Poison, Basic", "")
def _basic_poison() -> list[dict[str, Any]]:
    cost, weapons, ammo, a, b, n, die, dtype, mins, unit = one(
        r"^As a (Bonus Action), you can use a vial of Basic Poison to coat (one) "
        r"weapon or up to (three) pieces of ammunition\. A creature that takes "
        r"(Piercing) or (Slashing) damage from the poisoned weapon or ammunition "
        r"takes an extra (\d+)(d\d+) (Poison) damage\. Once applied, the poison "
        r"retains potency for (\d+) (minute) or until its damage is dealt, "
        r"whichever comes first\.$",
        item_section("Poison, Basic"),
    )
    return [
        gear_rule(
            "coat_weapon_or_ammunition",
            ammunition=NUMBER[ammo],
            cost=COST[cost],
            weapons=NUMBER[weapons],
        ),
        gear_rule(
            "coated_hit_extra_damage",
            damage_type=dtype.lower(),
            dice=dice(n, die),
            on_damage_types=[a.lower(), b.lower()],
        ),
        gear_rule(
            "coating_potency",
            ends_when_damage_dealt=True,
            lasts={"amount": int(mins), "or_until": None, "unit": unit},
        ),
    ]


@entry("@Costume", "")
def _costume() -> list[dict[str, Any]]:
    one(
        r"^While wearing a Costume, you have (Advantage) on any ability check you "
        r"make to impersonate the person or type of person it represents\.$",
        item_section("Costume"),
    )
    return [gear_rule("worn_impersonation_advantage")]


@entry("@Quiver", "")
def _quiver() -> list[dict[str, Any]]:
    n, item = one(r"^A Quiver holds up to (\d+) (Arrows)\.$", item_section("Quiver"))
    return [gear_rule("holds_items", count=int(n), holds_item=gear_component(item))]


@entry("@Climber's Kit", "")
def _climbers_kit() -> list[dict[str, Any]]:
    action, fall, move, undo = one(
        r"As a (Utilize) action, you can use the Climber's Kit to anchor yourself; "
        r"when you do, you can't fall more than (\d+) feet from the anchor point, and "
        r"you can't move more than (\d+) feet from there without undoing the anchor "
        r"as a (Bonus Action)\.$",
        item_section("Climber's Kit"),
    )
    return [
        gear_rule(
            "anchor",
            action=f"glossary.{action.lower()}",
            cost="action",
            max_fall_ft=int(fall),
            max_move_ft=int(move),
            undo_cost=COST[undo],
        )
    ]


@entry("@Grappling Hook", "")
def _grappling_hook() -> list[dict[str, Any]]:
    action, feet, dc, ability, skill, rope = one(
        r"^As a (Utilize) action, you can throw the Grappling Hook at a railing, a "
        r"ledge, or another catch within (\d+) feet of yourself, and the hook catches "
        r"on if you succeed on a DC (\d+) (Dexterity) \((Acrobatics)\) check\. If you "
        r"tied a (Rope) to the hook, you can then climb it\.$",
        item_section("Grappling Hook"),
    )
    return [
        gear_rule(
            "throw_hook_to_catch",
            action=f"glossary.{action.lower()}",
            check=skill_check(ability, skill),
            cost="action",
            dc=int(dc),
            within_ft=int(feet),
        ),
        gear_rule("climb_tied_rope", requires_item=gear_component(rope)),
    ]


@entry("@Pole", "")
def _pole() -> list[dict[str, Any]]:
    feet, ability, skill, high, long_ = one(
        r"^A Pole is 10 feet long\. You can use it to touch something up to (\d+) "
        r"feet away\. If you must make a (Strength) \((Athletics)\) check as part of "
        r"a (High) or (Long) Jump, you can use the Pole to vault, giving yourself "
        r"Advantage on the check\.$",
        item_section("Pole"),
    )
    return [
        gear_rule("touch_at_reach", within_ft=int(feet)),
        gear_rule(
            "vault_jump_advantage",
            check=skill_check(ability, skill),
            for_rules=[
                f"glossary.{high.lower()}_jump",
                f"glossary.{long_.lower()}_jump",
            ],
        ),
    ]


@entry("@Spikes, Iron", "")
def _iron_spikes() -> list[dict[str, Any]]:
    n, action = one(
        r"^Iron Spikes come in bundles of (ten)\. As a (Utilize) action, you can use "
        r"a blunt object, such as a Light Hammer, to hammer a spike into wood, earth, "
        r"or a similar material\.",
        item_section("Spikes, Iron"),
    )
    return [
        gear_rule("sold_in_bundles", count=NUMBER[n]),
        gear_rule("hammer_spike", action=f"glossary.{action.lower()}", cost="action"),
    ]


@entry("@Block and Tackle", "")
def _block_and_tackle() -> list[dict[str, Any]]:
    (n,) = one(
        r"^A Block and Tackle allows you to hoist up to (four) times the weight you "
        r"can normally lift\.$",
        item_section("Block and Tackle"),
    )
    return [gear_rule("hoist_multiple_of_lift", lift_multiplier=NUMBER[n])]


def printed() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the facts the SRD prints for C28, re-parsed
    (several entries may add to one component)."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record, comp, fn in ENTRIES:
        if record.startswith("@"):  # an SRD item name: its accepted C27 component
            item = equipment_ref(record[1:])
            record, comp = item["record_key"], item["component_key"]
        out.setdefault((record, comp), []).extend(fn())
    return out


# --- Fact qualifiers: when an accepted (or C28) fact applies -----------------
#
# Each entry re-reads the sentence stating the condition and names the fact it
# conditions (as printed) and the stated relation. The relation vocabulary is
# schema 40's; the SRD decides which relation and whether it is negated.

Qualified = list[tuple[dict[str, Any], dict[str, Any]]]
QUALIFIERS: list[tuple[str, str, Callable[[], Qualified]]] = []


def qualifier(record: str, comp: str) -> Callable[[Callable[[], Qualified]], Any]:
    def add(fn: Callable[[], Qualified]) -> Any:
        QUALIFIERS.append((record, comp, fn))
        return fn

    return add


def applies(kind: str, *, negated: bool = False, **field: Any) -> dict[str, Any]:
    """An applicability payload: the schema-3 keys always, a schema-40 field
    (perception, target_role) only when stated."""
    out: dict[str, Any] = {
        "any_of": [],
        "comparison": None,
        "kind": kind,
        "negated": negated,
        "phase": None,
        "quantity": None,
        "trigger": None,
        "value": field.pop("value", None),
    }
    out.update(field)
    return out


def roll_state(
    state: str, actor: str, context: str, ability: str | None = None, **more: str
) -> dict[str, Any]:
    roll: dict[str, Any] = {"ability": ability, "actor": actor, "context": context}
    roll.update(more)
    return {"family": "advantage", "roll": roll, "state": state.lower()}


def auto_fail() -> dict[str, Any]:
    return {
        "family": "automatic_outcome",
        "outcome": "failure",
        "roll": {"ability": None, "actor": "subject", "context": "ability_check"},
    }


@qualifier("play.exploration", "lightly_obscured")
def _q_lightly() -> Qualified:
    state, ability, skill, sense = one(
        r"you have (Disadvantage) on (Wisdom) \((Perception)\) checks that rely on "
        r"(sight)\.$",
        lines("playing-the-game.md"),
    )
    return [
        (
            roll_state(
                state, "subject", "ability_check", ability.lower(), skill=skill.lower()
            ),
            applies("perception", perception=f"check_requires_{sense}"),
        )
    ]


def _q_heavily(
    file: str, heads: tuple[str, ...], sentence: str
) -> Callable[[], Qualified]:
    """Blinded only while trying to see something in the space (increment 6):
    the glossary's and Playing the Game's own sentence, each on its own
    component; the second qualifies C27's accepted fact."""

    def fn() -> Qualified:
        (cond,) = one(sentence, section(file, *heads))
        fact = {
            "condition": cond.lower(),
            "effect": "applies",
            "family": "condition_effect",
        }
        return [
            (
                fact,
                applies("perception", perception="trying_to_see_into_obscured_space"),
            )
        ]

    return fn


QUALIFIERS.append(
    (
        "glossary.heavily_obscured",
        "heavily_obscured",
        _q_heavily(
            "rules-glossary.md",
            ("#### Heavily Obscured",),
            r"^You have the (Blinded) condition while trying to see something in a "
            r"Heavily Obscured space\.",
        ),
    )
)
QUALIFIERS.append(
    (
        "play.exploration",
        "heavily_obscured",
        _q_heavily(
            "playing-the-game.md",
            ("## Exploration",),
            r"You have the (Blinded) condition \(see \"Rules Glossary\"\) when trying "
            r"to see something there\.$",
        ),
    )
)


@qualifier("glossary.lightly_obscured", "lightly_obscured")
def _q_glossary_lightly() -> Qualified:
    fact, sense = _glossary_lightly()
    return [(fact, applies("perception", perception=f"check_requires_{sense}"))]


def _q_cant(name: str, sense: str) -> Callable[[], Qualified]:
    def fn() -> Qualified:
        (found,) = one(
            rf"automatically fail any ability check that requires ({sense})\.$",
            section("rules-glossary.md", f"#### {name} [Condition]"),
        )
        return [
            (auto_fail(), applies("perception", perception=f"check_requires_{found}"))
        ]

    return fn


QUALIFIERS.append(("glossary.blinded", "cant_see", _q_cant("Blinded", "sight")))
QUALIFIERS.append(("glossary.deafened", "cant_hear", _q_cant("Deafened", "hearing")))


@qualifier("glossary.dodge", "dodge_benefits")
def _q_dodge() -> Qualified:
    (state,) = one(
        r"any attack roll made against you has (Disadvantage) if you can see the "
        r"attacker,",
        section("rules-glossary.md", "#### Dodge [Action]"),
    )
    return [
        (
            roll_state(state, "against_subject", "attack_roll"),
            applies("perception", perception="subject_sees_counterpart"),
        )
    ]


@qualifier("glossary.frightened", "ability_checks_and_attacks_affected")
def _q_frightened() -> Qualified:
    (state,) = one(
        r"^_Ability Checks and Attacks Affected\._ You have (Disadvantage) on ability "
        r"checks and attack rolls while the source of fear is within line of sight\.$",
        section("rules-glossary.md", "#### Frightened [Condition]"),
    )
    when = applies("perception", perception="condition_source_in_line_of_sight")
    return [
        (roll_state(state, "subject", context), when)
        for context in ("ability_check", "attack_roll")
    ]


@qualifier("glossary.grappled", "attacks_affected")
def _q_grappled() -> Qualified:
    (state,) = one(
        r"^_Attacks Affected\._ You have (Disadvantage) on attack rolls against any "
        r"target other than the grappler\.$",
        section("rules-glossary.md", "#### Grappled [Condition]"),
    )
    return [
        (
            roll_state(state, "subject", "attack_roll"),
            applies("target_role", negated=True, target_role="condition_source"),
        )
    ]


@qualifier("glossary.invisible", "attacks_affected")
def _q_invisible() -> Qualified:
    against, own = one(
        r"^_Attacks Affected\._ Attack rolls against you have (Disadvantage), and your "
        r"attack rolls have (Advantage)\. If a creature can somehow see you, you don't "
        r"gain this benefit against that creature\.$",
        section("rules-glossary.md", "#### Invisible [Condition]"),
    )
    when = applies("perception", negated=True, perception="counterpart_sees_subject")
    return [
        (roll_state(against, "against_subject", "attack_roll"), when),
        (roll_state(own, "subject", "attack_roll"), when),
    ]


@qualifier("glossary.hide", "hide_check")
def _q_hide() -> Qualified:
    dc, ability, skill = one(
        r"you must succeed on a DC (\d+) (Dexterity) \((Stealth)\) check .*, and you "
        r"must be out of any enemy's line of sight;",
        section("rules-glossary.md", "#### Hide [Action]"),
    )
    check_ = {
        "ability": ability.lower(),
        "context": "ability_check",
        "dc_kind": "fixed",
        "dc_value": int(dc),
        "family": "ability_check",
        "skill": skill.lower(),
    }
    return [
        (
            check_,
            applies(
                "perception", negated=True, perception="subject_in_enemy_line_of_sight"
            ),
        )
    ]


@qualifier("glossary.prone", "attacks_against_affected")
def _q_prone() -> Qualified:
    near, feet, far = one(
        r"An attack roll against you has (Advantage) if the attacker is within (\d+) "
        r"feet of you\. Otherwise, that attack roll has (Disadvantage)\.$",
        section("rules-glossary.md", "#### Prone [Condition]"),
    )
    return [
        (
            roll_state(near, "against_subject", "attack_roll"),
            applies("roller_within_feet", value=int(feet)),
        ),
        (
            roll_state(far, "against_subject", "attack_roll"),
            applies("roller_within_feet", negated=True, value=int(feet)),
        ),
    ]


#: A qualifier on a fact of one option of an actor-choice component: the
#: option's printed name, in lower snake case (increment 8: Help).
QUALIFIER_OPTION: dict[tuple[str, str], str] = {}


@qualifier("glossary.help", "assistance")
def _q_help() -> Qualified:
    body = section("rules-glossary.md", "#### Help [Action]")
    (option,) = one(
        r"^_(Assist an Ability Check)\._ Choose one of your skill or tool ", body
    )
    QUALIFIER_OPTION[("glossary.help", "assistance")] = (
        option.lower().replace("assist an ", "assist_").replace(" ", "_")
    )
    state, ally_roll = one(
        r"That ally has (Advantage) on the (next ability check) they make with the "
        r"chosen skill or tool\.",
        body,
    )
    fact = {
        **roll_state(state, "ally", "ability_check"),
        "use_limit": "next_qualifying_roll",
    }
    assert ally_roll == "next ability check"
    return [(fact, applies("roll_with_helpers_chosen_proficiency"))]


def printed_qualifiers() -> dict[tuple[str, str], list[dict[str, Any]]]:
    """(record, component) -> the qualifiers the SRD states for C28, as the
    oracle serializes them (by the qualified fact's content key, in its
    option's scope where the component is an actor choice)."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record, comp, fn in QUALIFIERS:
        assert (record, comp) not in out, (record, comp)
        pairs = fn()
        out[(record, comp)] = [
            {
                "applies_when": when,
                "fact_key": fact_key(target),
                "option_key": QUALIFIER_OPTION.get((record, comp), ""),
            }
            for target, when in pairs
        ]
    return out


# ---------------------------------------------------------------------------
# The delta
# ---------------------------------------------------------------------------


def canon(x: Any) -> str:
    return json.dumps(x, sort_keys=True)


def fact_key(payload: dict[str, Any]) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def every_fact(comp: dict[str, Any]) -> list[dict[str, Any]]:
    return [*comp["facts"], *(f for o in comp["options"] for f in o["facts"])]


def named(payload: Any, field: str = "") -> list[tuple[str, str]]:
    """The components a payload names."""
    if isinstance(payload, dict):
        if set(payload) == {"record_key", "component_key"}:
            return [(payload["record_key"], payload["component_key"])]
        return [x for k, v in payload.items() for x in named(v, k)]
    if isinstance(payload, list):
        return [x for v in payload for x in named(v, field)]
    return []


def own_spans(rep: dict[str, Any]) -> dict[tuple[str, str], set[str]]:
    """Each component's own spans: those bound to it, or, for a component
    binding no prose (a structured one, such as Dodge's benefits_lost), the
    spans of its primary component claims."""
    out: dict[tuple[str, str], set[str]] = {}
    for b in rep["prose_bindings"]:
        out.setdefault((b["record_key"], b["component_key"]), set()).add(b["span_id"])
    unbound: dict[tuple[str, str], set[str]] = {}
    for p in rep["provenance"]:
        if (p["target_kind"], p["role"]) == ("component", "primary"):
            key = (p["target_key"][0], p["target_key"][1])
            assert len(p["target_key"]) == 2, p
            if key not in out:
                unbound.setdefault(key, set()).add(p["span_id"])
    return {**out, **unbound}


def check(base: Path, preview: Path, report: Path) -> dict[str, Any]:
    for path in (base, preview):
        if not path.exists():
            raise SystemExit(f"not found: {path.name} (preview built?)")
    old_bytes, new_bytes = base.read_bytes(), preview.read_bytes()
    G, P = json.loads(old_bytes), json.loads(new_bytes)
    want = printed()
    qwant = printed_qualifiers()
    assert b"SIMULATION" not in old_bytes, "the base is not a recorded successor"

    differing = sorted(k for k in G.keys() | P.keys() if G.get(k) != P.get(k))
    assert differing == [
        "acceptance",
        "obligations",
        "representation",
        "representation_schema",
        "review_units",
    ], differing
    assert (G["representation_schema"], P["representation_schema"]) == (OLD, NEW)

    gr, pr = G["representation"], P["representation"]
    for name in ("records", "prose_bindings", "relationships", "references"):
        assert gr[name] == pr[name], name
    gc = {(x["record_key"], x["semantic_key"]): x for x in gr["components"]}
    pc = {(x["record_key"], x["semantic_key"]): x for x in pr["components"]}
    assert len(gc) == len(gr["components"]) == len(pr["components"]) == len(pc)
    assert gc.keys() == pc.keys()
    changed = {k for k in gc if gc[k] != pc[k]}
    expected = set(want) | set(qwant)
    assert changed == expected, {
        "changed_not_printed": sorted("/".join(k) for k in changed - expected),
        "printed_not_changed": sorted("/".join(k) for k in expected - changed),
    }

    handling, mixed, structured, reasons, qualified = {}, [], [], {}, {}
    for k in sorted(changed):
        before, after = gc[k], pc[k]
        assert sorted(map(canon, after["facts"])) == sorted(
            map(canon, [*before["facts"], *want.get(k, [])])
        ), k
        if k not in want:  # gains only qualifiers: its facts and handling stay
            assert before["handling"] == after["handling"] == "mixed", k
        elif before["handling"] == "mixed":
            assert after["handling"] == "mixed" and before["facts"], k
            mixed.append("/".join(k))
        elif before["handling"] == "structured":
            # Facts beside the accepted ones; handling and applicability stay.
            assert after["handling"] == "structured" and before["facts"], k
            assert not before["options"], k
            structured.append("/".join(k))
        else:
            assert (before["handling"], after["handling"]) == (
                "prose_bound",
                "mixed",
            ), k
            assert not before["facts"] and not before["options"], k
            handling["/".join(k)] = ["prose_bound", "mixed"]
        # Applicability never moves; a component gaining facts states none,
        # unless it was structured with its own accepted applicability.
        assert before["applies_when"] == after["applies_when"], k
        assert (
            k not in want
            or after["applies_when"] is None
            or before["handling"] == "structured"
        ), k
        # Exactly the printed qualifiers, none accepted before, each naming one
        # fact the component holds after, by its content key.
        assert sorted(map(canon, after["fact_qualifiers"])) == sorted(
            map(canon, [*before["fact_qualifiers"], *qwant.get(k, [])])
        ), k
        if k in qwant:
            assert before["fact_qualifiers"] == [], k
            # Scoped: the component's own facts, or the named option's.
            scope = {"": after["facts"]}
            scope.update({o["semantic_key"]: o["facts"] for o in after["options"]})
            assert not (after["facts"] and after["options"]), k
            assert all(
                Counter(fact_key(f) for f in scope[q["option_key"]])[q["fact_key"]] == 1
                for q in qwant[k]
            ), k
            qualified["/".join(k)] = len(qwant[k])
        # An accepted irreducibility reason stays with the prose it explains.
        assert (
            before["irreducibility_reason_code"] == after["irreducibility_reason_code"]
        )
        if after["irreducibility_reason_code"] is not None:
            reasons["/".join(k)] = after["irreducibility_reason_code"]
        ignore = {"facts": 0, "handling": 0, "fact_qualifiers": 0}
        assert {**before, **ignore} == {**after, **ignore}, k
    # Each component a C28 fact names is accepted and does not move.
    kept = sorted({n for fs in want.values() for f in fs for n in named(f)} - changed)
    for k in kept:
        assert k in gc and pc[k] == gc[k], k

    def family_count(X: dict[tuple[str, str], Any]) -> Counter[str]:
        return Counter(f["family"] for comp in X.values() for f in every_fact(comp))

    gf, pf = family_count(gc), family_count(pc)
    added_families = Counter(f["family"] for fs in want.values() for f in fs)
    assert pf - gf == added_families and not gf - pf
    added_facts = Counter(canon([list(k), f]) for k, fs in want.items() for f in fs)
    facts = [
        Counter(canon([list(k), f]) for k, comp in X.items() for f in every_fact(comp))
        for X in (gc, pc)
    ]
    assert facts[1] - facts[0] == added_facts and not facts[0] - facts[1]

    # Provenance: nothing removed; each added claim is a contextual fact claim,
    # naming its fact by content, on a span bound to its own component.
    gp, pp = Counter(map(canon, gr["provenance"])), Counter(
        map(canon, pr["provenance"])
    )
    assert not gp - pp, "a recorded provenance claim was removed"
    added = [json.loads(x) for x in (pp - gp).elements()]
    bound = own_spans(gr)
    targets: dict[tuple[str, ...], tuple[tuple[str, str], dict[str, Any]]] = {
        (*k, fact_key(f)): (k, f) for k, fs in want.items() for f in fs
    }
    assert len(targets) == sum(map(len, want.values())), "two printed facts are one"
    claimed: dict[tuple[str, ...], list[str]] = {t: [] for t in targets}
    qclaimed: dict[tuple[str, ...], list[str]] = {
        (*k, q["fact_key"], q["option_key"]): [] for k, qs in qwant.items() for q in qs
    }
    assert len(qclaimed) == sum(map(len, qwant.values())), "a fact qualified twice"
    for claim in added:
        target = tuple(claim["target_key"])
        if claim["target_kind"] == "fact_qualifier":
            assert claim["role"] == "contextual" and target in qclaimed, claim
            assert claim["span_id"] in bound[target[:2]], claim
            qclaimed[target].append(claim["span_id"])
            continue
        assert (claim["target_kind"], claim["role"]) == ("fact", "contextual"), claim
        assert target in targets, claim
        key, _ = targets[target]
        assert claim["span_id"] in bound[key], claim
        claimed[target].append(claim["span_id"])
    assert all(s and len(s) == len(set(s)) for s in claimed.values()), claimed
    assert all(s and len(s) == len(set(s)) for s in qclaimed.values()), qclaimed
    assert len(pr["provenance"]) == len(gr["provenance"]) + len(added)

    gu = {u["unit_id"]: u for u in G["review_units"]}
    pu = {u["unit_id"]: u for u in P["review_units"]}
    assert gu.keys() == pu.keys() and len(gu) == len(G["review_units"])
    units = sorted(u for u in gu if gu[u] != pu[u])
    rules = []
    for u in units:
        assert {**gu[u], "expected_rules": 0} == {**pu[u], "expected_rules": 0}
        assert [r for r in pu[u]["expected_rules"] if r in gu[u]["expected_rules"]] == (
            gu[u]["expected_rules"]
        )
        rules += [
            r for r in pu[u]["expected_rules"] if r not in gu[u]["expected_rules"]
        ]
    # One expected rule per component, family and span set of a fact.
    expect = {
        (*targets[t][0], targets[t][1]["family"], *sorted(s))
        for t, s in claimed.items()
    }
    got = [
        (r["record_key"], r["component_key"], r["fact_family"], *r["source_span_ids"])
        for r in rules
    ]
    assert sorted(got) == sorted(expect) and len(got) == len(set(got)), rules

    gob = {o["record_key"]: o for o in G["obligations"]}
    pob = {o["record_key"]: o for o in P["obligations"]}
    assert gob.keys() == pob.keys() and len(gob) == len(G["obligations"])
    moved = sorted(k for k in gob if gob[k] != pob[k])
    # A record already holding a family it gains does not move.
    assert set(moved) <= {k[0] for k in want}, moved
    for r in sorted({k[0] for k in want}):
        assert {**pob[r], "structured_fact_families": 0} == {
            **gob[r],
            "structured_fact_families": 0,
        }
        assert sorted(pob[r]["structured_fact_families"]) == sorted(
            {
                *gob[r]["structured_fact_families"],
                *(f["family"] for k, fs in want.items() if k[0] == r for f in fs),
            }
        ), r

    # The touched batches: those accepting the spans the changed components are
    # bound to, read from the base alone.
    span_batch = {r["span_id"]: r["batch_id"] for r in G["acceptance"]["records"]}
    batches = {span_batch[s] for k in changed for s in bound[k]}
    ga, pa = G["acceptance"], P["acceptance"]
    assert ga.keys() == pa.keys()
    assert pa["lifts"][:-1] == ga["lifts"]
    lift = pa["lifts"][-1]
    assert (lift["from_version"], lift["from_hash"]) == (OLD["version"], OLD["hash"])
    assert (lift["to_version"], lift["to_hash"]) == (NEW["version"], NEW["hash"])
    assert lift["lift_id"] == LIFT and ga["lifts"][-1]["lift_id"] == PRIOR_LIFT
    assert ga["reference_resolution_records"] == pa["reference_resolution_records"]
    touched: dict[str, Any] = {}
    for coll, allowed_fields in EVIDENCE.items():
        g = [r for r in ga[coll] if r["batch_id"] not in batches]
        p = [r for r in pa[coll] if r["batch_id"] not in batches]
        assert g == p, coll
        for batch in sorted(batches):
            a = [r for r in ga[coll] if r["batch_id"] == batch]
            b = [r for r in pa[coll] if r["batch_id"] == batch]
            assert len(a) == len(b) > 0, (coll, batch)
            fields = {
                k
                for x, y in zip(a, b, strict=True)
                for k in x.keys() | y.keys()
                if x.get(k) != y.get(k)
            }
            assert fields <= allowed_fields, (coll, batch, sorted(fields))
            touched[f"{coll}.{batch}"] = {
                "rows": len(b),
                "fields_differing": sorted(fields),
            }
    all_batches = {r["batch_id"] for r in ga["batches"]}
    for anchor in pa["schema_anchors"]:
        if anchor["batch_id"] in batches:
            assert (anchor["schema_version"], anchor["schema_hash"]) == (
                NEW["version"],
                NEW["hash"],
            ), anchor
    simulated = {
        r["batch_id"]
        for coll in ("records", "review_unit_records")
        for r in pa[coll]
        if "SIMULATION" in r["reviewer"]
    }
    assert simulated == batches, (sorted(simulated), sorted(batches))
    for name in ("spans", "reference_resolutions", "release_binding"):
        assert G[name] == P[name], name

    return {
        "label": "independent delta check; standard library only; review material",
        "base_sha256": hashlib.sha256(old_bytes).hexdigest(),
        "preview_sha256": hashlib.sha256(new_bytes).hexdigest(),
        "sources_sha256": {
            n: hashlib.sha256((SRC / n).read_bytes()).hexdigest()
            for n in sorted(_FILES)
        },
        "top_level_keys_differing": differing,
        "schema": [OLD, NEW],
        "components_changed": sorted("/".join(k) for k in changed),
        "facts_added_equal_the_printed_entries": {
            "/".join(k): want[k] for k in sorted(want)
        },
        "facts_added": sum(map(len, want.values())),
        "handling_changes": handling,
        "facts_added_to_mixed": mixed,
        "facts_added_to_structured": structured,
        "irreducibility_reasons_kept": reasons,
        "qualifiers_added_equal_the_printed_entries": {
            "/".join(k): qwant[k] for k in sorted(qwant)
        },
        "qualifiers_added_per_component": qualified,
        "qualifier_claimed_spans": {
            "/".join(t[:2]) + ":fact_qualifier:" + t[2]: sorted(s)
            for t, s in sorted(qclaimed.items())
        },
        "named_components_unchanged": sorted("/".join(k) for k in kept),
        "every_other_fact_unchanged": True,
        "new_family_counts_after": {f: pf[f] for f in sorted(added_families)},
        "components_before_after": [len(gr["components"]), len(pr["components"])],
        "provenance_before_after": [len(gr["provenance"]), len(pr["provenance"])],
        "provenance_removed": 0,
        "claims_added": len(added),
        "claimed_spans": {
            "/".join(t[:2]) + ":" + targets[t][1]["family"] + ":" + t[2]: sorted(s)
            for t, s in sorted(claimed.items())
        },
        "review_units_changed": units,
        "expected_rules_added": len(rules),
        "obligations_changed": moved,
        "collections_identical": [
            "records",
            "prose_bindings",
            "relationships",
            "references",
            "spans",
            "reference_resolutions",
            "release_binding",
            "acceptance.reference_resolution_records",
        ],
        "lift_added": lift["lift_id"],
        "touched_batches": sorted(batches),
        "other_batches_identical_in_order": len(all_batches - batches),
        "touched_batch_rows": touched,
        "simulated_evidence_only_on": sorted(simulated),
        "result": "all checks passed",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, default=C27)
    parser.add_argument("--preview", type=Path, default=PREVIEW)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    report = check(args.base, args.preview, args.report)
    text = (json.dumps(report, indent=1, sort_keys=True) + "\n").encode("utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    if args.report.exists():
        assert args.report.read_bytes() == text, "delta report differs from this run"
        print("delta report identical to existing")
    else:
        args.report.write_bytes(text)
        print("delta report written")
    print(report["preview_sha256"], report["result"])


if __name__ == "__main__":
    main()
