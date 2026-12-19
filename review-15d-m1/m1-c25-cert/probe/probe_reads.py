"""CRD Issue 15d (#231) M1: the C25 runtime's authority reads, probed on the
native C25 PREVIEW with the real schema-37 classes. Review evidence only: it
records, accepts, selects, publishes and activates nothing.

**HISTORICAL: pre-fix evidence; not rerunnable against the current tree.** It
ran only against the head-sandbox snapshot with ``inspiration.py``
``99c97e76…`` (which still had ``_BY`` / ``awarded_by``) and ``auras.py``
``784c2aaf…`` (before the certification fix), with C24 still selected. The
current tree has since dropped ``inspiration._BY``, certifies the auras in
``auras.executable`` and selects recorded C25. Its outputs
(``probe-reads.json``, ``probe-reads-simulated-fix.json``) record what that
snapshot did. The current behaviour is evidenced by
``tests/pipeline/rpg/test_award_aura_certification.py``. Its
``another-release`` rows fed a reader a synthetic binding directly; the
normal loader binds only a ready release of the same package, and each
operation certifies the release once.

Runs in a *head sandbox*: a copy of this working tree's ``src/afterworlds``
(peers' runtime as it stood) with only the four schema-37 files of the C25
native sandbox swapped in (``.claude-pr/m1-award-scratch/make_head_sandbox.py``).
The shared tree cannot import schema 37, so this is the only place the real
``ComponentReference`` / tuple / no-field classes reach the runtime. Recorded
C24 stays the certified release; for the C25 rows ``CERTIFIED_RELEASE`` is
patched **in memory only** to the preview's projection, as a recording would.

Each row runs one real reader on one subject and records what it did: an
executed result, or the refusal's kind and text. Override rows mark the
read component ``supplied_by_override_id`` (its exact C25 payload kept), so a
reader that still executes has admitted it by shape alone. Run from the
repository root:

    venv/Scripts/python.exe -I review-15d-m1/m1-c25-cert/probe/probe_reads.py \
        .claude-pr/m1-award-scratch/src-head
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HEAD = Path(sys.argv[1]).resolve()
PREVIEW = (
    REPO
    / "review-15d-m1/native-c25/preview/srd-5-2-1-corpus-8781d4e0-a3b-c25-PREVIEW.json"
)
PREVIEW_SHA256 = "97e3e38220680c1194017dc91cb729ec98c74eb845eef6dc853168d146bdbf86"  # noqa: E501  # pragma: allowlist secret
#: ``--simulate-fix``: the two runtime changes ``README.md`` asks for, applied
#: in memory only (``auras.typed`` admits a typed feature through
#: ``_require_release`` + ``certify_template``; the award reads no
#: ``awarded_by``), to show they close every divergent row.
SIMULATE = "--simulate-fix" in sys.argv[2:]
OUT = HERE / ("probe-reads-simulated-fix.json" if SIMULATE else "probe-reads.json")
sys.dont_write_bytecode = True
sys.path[:0] = [str(HEAD), str(REPO)]

import afterworlds  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(HEAD), afterworlds.__file__
assert hashlib.sha256(PREVIEW.read_bytes()).hexdigest() == PREVIEW_SHA256

from afterworlds.ingestion.mechanical.oracle import load_accepted_inputs  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    AbilityScore,
    ConditionKind,
    representation_schema_hash,
)
from afterworlds.models.rpg import RollProposal  # noqa: E402
from afterworlds.pipeline.rpg import (  # noqa: E402
    auras,
    bystanders,
    capability,
    inspiration,
    lifecycle,
    rage,
    saves,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal  # noqa: E402
from afterworlds.pipeline.rpg.conditions import effective  # noqa: E402
from afterworlds.pipeline.rpg.defense import condition_immune  # noqa: E402
from afterworlds.services.dnd5e_state.authority import AuthorityIndex  # noqa: E402
from tests.pipeline.rpg.test_auras import (  # noqa: E402
    DEVOTION_OATH,
    PALADIN,
    _berserker_6,
    _covered,
    _dying,
    _key,
    _pc,
)
from tests.pipeline.rpg.test_creature_attacks import _ref  # noqa: E402
from tests.services.dnd5e_state.builders import index_for, real_index  # noqa: E402

assert representation_schema_hash().startswith("10d8d40c")  # schema 37
C24_RELEASE = capability.CERTIFIED_RELEASE
C24 = real_index()
C25 = index_for(load_accepted_inputs(PREVIEW))
C25_RELEASE = (
    C25.binding.package_uuid,
    C25.binding.release_version,
    C25.binding.mechanical_projection_uuid,
)
assert C24.binding.mechanical_projection_uuid == C24_RELEASE[2]
AWARD = ("play.d20_tests", "gaining_heroic_inspiration")
LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")

if SIMULATE:
    _executable = auras.executable

    def _certifies(index: AuthorityIndex, feature: str) -> bool:
        try:
            capability._require_release(index, feature)
            capability.certify_template(index, feature)
        except AdjudicationRefusal:
            return False
        return True

    def _admitted(character: Any) -> frozenset[str]:
        """``executable`` admitting only what certifies: an uncertified
        feature (another release, an override) is not executed, so the
        existing contributor holds refuse it where it could change a roll."""
        out = set(_executable(character))
        index = character.index
        if index is None:
            return frozenset()
        out = {k for k in out if _certifies(index, k)}
        held = auras._held(character)
        if auras.EXPANSION in held and not _certifies(index, auras.EXPANSION):
            out.discard(auras.PROTECTION)
        if auras.PROTECTION not in out:
            out -= auras.IMMUNITY.keys()
        return frozenset(out)

    auras.executable = _admitted  # type: ignore[assignment]
    inspiration._BY = None  # type: ignore[assignment]


def select(release: tuple[UUID, str, UUID]) -> None:
    """In memory only: what a recording's selection would set."""
    capability.CERTIFIED_RELEASE = release


def overridden(index: AuthorityIndex, record: str, component: str) -> AuthorityIndex:
    """*index* with *record*/*component* marked as supplied by an override,
    its payload unchanged."""
    rec = index.records[record]
    comps = tuple(
        (
            dataclasses.replace(c, supplied_by_override_id="house")
            if c.semantic_key == component
            else c
        )
        for c in rec.components
    )
    return dataclasses.replace(
        index,
        records={**index.records, record: dataclasses.replace(rec, components=comps)},
    )


def stripped(index: AuthorityIndex, record: str, component: str) -> AuthorityIndex:
    """*index* with *record*/*component*'s C25 facts removed (progression kept)."""
    from afterworlds.ingestion.mechanical.representation import ProgressionEntryFact

    rec = index.records[record]
    comps = tuple(
        (
            dataclasses.replace(
                c,
                facts=tuple(
                    f for f in c.facts if isinstance(f.fact, ProgressionEntryFact)
                ),
            )
            if c.semantic_key == component
            else c
        )
        for c in rec.components
    )
    return dataclasses.replace(
        index,
        records={**index.records, record: dataclasses.replace(rec, components=comps)},
    )


def run(call: Callable[[], Any]) -> dict[str, Any]:
    try:
        value = call()
    except AdjudicationRefusal as r:
        return {"refused": r.kind.value, "detail": r.detail}
    return {"executed": value}


ROWS: dict[str, dict[str, Any]] = {}


def row(name: str, call: Callable[[], Any], expect: str, note: str = "") -> None:
    got = run(call)
    outcome = "refused" if "refused" in got else "executed"
    ROWS[name] = {**got, "expected": expect, "as_expected": outcome == expect}
    if note:
        ROWS[name]["note"] = note


# -- the shape read --------------------------------------------------------------

for key in auras.SHAPES:
    select(C24_RELEASE)
    row(f"typed/c24/{key}", lambda k=key: auras.typed(C24, k), "executed")
    select(C25_RELEASE)
    row(f"typed/c25/{key}", lambda k=key: auras.typed(C25, k), "executed")
    ROWS[f"typed/c24/{key}"]["as_expected"] = (
        ROWS[f"typed/c24/{key}"].get("executed") is False
    )
    ROWS[f"typed/c25/{key}"]["as_expected"] = (
        ROWS[f"typed/c25/{key}"].get("executed") is True
    )


def hero(index: AuthorityIndex, held: bool) -> Any:
    pc = _pc("classes.fighter", 1, index=index)
    state = pc.stored.state.model_copy(update={"heroic_inspiration": held})
    return dataclasses.replace(pc, stored=dataclasses.replace(pc.stored, state=state))


def award(index: AuthorityIndex, held: bool = False) -> Any:
    rec = inspiration.award(hero(index, held), "probe", gm_cheating=False)
    out = json.loads(rec.modifiers_json)
    return {
        "outcome": out["outcome"],
        "effects": [e.operation for e in rec.sheet_effects],
        "authorities": sorted(out["authorities"]),
    }


# -- the GameMaster's award ---------------------------------------------------------

select(C24_RELEASE)
row("award/c24", lambda: award(C24), "refused", "C24 types no award: refused by name")
select(C25_RELEASE)
row(
    "award/c25/as-is",
    lambda: award(C25),
    "executed",
    "the real C25 award fact has no field; the runtime requires awarded_by",
)
_BY = inspiration._BY
inspiration._BY = None  # type: ignore[assignment]  # simulates dropping the check
row("award/c25/without-awarded_by-check/gained", lambda: award(C25), "executed")
row(
    "award/c25/without-awarded_by-check/lost",
    lambda: award(C25, held=True),
    "executed",
)
for part in (AWARD, LIMIT):
    row(
        f"award/c25/without-awarded_by-check/override:{'/'.join(part)}",
        lambda p=part: award(overridden(C25, *p)),
        "refused",
    )
row(
    "award/c25/without-awarded_by-check/unread-component-marked",
    lambda: award(overridden(C25, "play.d20_tests", "contest")),
    "executed",
    "over-refusal control: a component the award does not read is marked; "
    "a real override would also list play.d20_tests in index.overridden, "
    "which rerolls._certified refuses unless it is authentic S1",
)
# The award's pinned set (capability.certify_award, this change).
select(C24_RELEASE)
row("certify_award/c24", lambda: capability.certify_award(C24), "executed")
select(C25_RELEASE)
row(
    "certify_award/c25-selected-pin-unmoved",
    lambda: capability.certify_award(C25),
    "refused",
    "selecting C25 without re-pinning AWARD_FINGERPRINT refuses the award",
)
_PIN = capability.AWARD_FINGERPRINT
capability.AWARD_FINGERPRINT = "e57636d00c0d1d2203f3fa048bfd3a996356a9a6aaf05a60a2ac8116850b52da"  # noqa: E501  # pragma: allowlist secret
row("certify_award/c25-repinned", lambda: capability.certify_award(C25), "executed")
for part in (AWARD, LIMIT):
    row(
        f"certify_award/c25-repinned/override:{'/'.join(part)}",
        lambda p=part: capability.certify_award(overridden(C25, *p)),
        "refused",
    )
row(
    "certify_award/c25-repinned/unread-component-marked",
    lambda: capability.certify_award(overridden(C25, "play.d20_tests", "contest")),
    "executed",
)
capability.AWARD_FINGERPRINT = _PIN
select(C24_RELEASE)
row(
    "award/c25-binding/c24-selected",
    lambda: award(C25),
    "refused",
    "the preview binding while C24 stays certified: another release",
)
inspiration._BY = _BY  # type: ignore[assignment]

# -- the auras and Mindless Rage on C25 ----------------------------------------------

select(C25_RELEASE)


def save(subject: Any, conditions: frozenset[Any] = frozenset()) -> Any:
    p = saves.prepare(subject, AbilityScore.WISDOM, 15, "t", conditions)
    return {
        "aura": p.breakdown.get("aura_of_protection"),
        "authorities": sorted(k for k in p.authorities if "paladin" in k),
    }


def immune(subject: Any, kind: ConditionKind) -> bool:
    return condition_immune(subject, kind)


def suppressed(subject: Any, index: AuthorityIndex, kind: ConditionKind) -> bool:
    return kind not in {e.condition for e in effective(subject, index)}


def death(subject: Any) -> Any:
    p = lifecycle.prepare(subject)
    return None if p.aura is None else {"bonus": p.aura[0], "authorities": p.aura[2]}


def enter_rage(subject: Any) -> Any:
    proposal = RollProposal(
        check_label="Rage",
        subsystem_tag="rage",
        visibility="shown",  # type: ignore[arg-type]
        operation="rage",
        rage="enter",
    )
    effects, provenance = rage.resolve(
        rage.prepare(proposal, subject), None, instance_id="probe"
    )
    return {
        "cleared": sorted(
            e.target for e in effects if e.operation == "clear_condition"
        ),
        "authorities": sorted(
            k for k in json.loads(provenance).get("authorities", {}) if "mindless" in k
        ),
    }


CH, FR = ConditionKind.CHARMED, ConditionKind.FRIGHTENED
WIZ = "classes.wizard"


def paths(index: AuthorityIndex, tag: str, expect: dict[str, str]) -> None:
    """The seven read paths, each on *index*."""
    pal6 = _pc(PALADIN, 6, index=index, charisma=16)
    dev7 = _pc(PALADIN, 7, DEVOTION_OATH, index=index, charisma=16)
    pal10 = _pc(PALADIN, 10, index=index)
    pal18 = _pc(PALADIN, 18, index=index, charisma=16)
    ally = _pc(WIZ, 3, index=index)
    charmed_ally = _pc(WIZ, 3, index=index, conditions=(CH,))
    down = _dying(_pc(WIZ, 3, index=index))
    raging = _berserker_6(index, raging=True)
    calm_charmed = _berserker_6(index, raging=False, conditions=(CH,))
    cases: dict[str, Callable[[], Any]] = {
        "own_save/paladin6": lambda: save(pal6),
        "own_save/paladin18_expansion": lambda: save(pal18),
        "ally_save/covered_by_paladin6": lambda: save(_covered(ally, pal6)),
        "no_save_hit/devotion7_charmed": lambda: immune(dev7, CH),
        "no_save_hit/courage10_frightened": lambda: immune(pal10, FR),
        "no_save_hit/ally_covered_by_devotion7": lambda: immune(
            _covered(ally, dev7), CH
        ),
        "suppression/charmed_ally_under_devotion7": lambda: suppressed(
            _covered(charmed_ally, dev7), index, CH
        ),
        "death_save/ally_covered_by_paladin6": lambda: death(_covered(down, pal6)),
        "relentless_style_save/raging_berserker_charmed_save": lambda: save(
            raging, frozenset({CH})
        ),
        "mindless/raging_immune": lambda: immune(raging, CH),
        "mindless/rage_entry_ends_charmed": lambda: enter_rage(calm_charmed),
        # The operation's guard before any die (service._auras): a named
        # holder whose aura is not executed refuses here.
        "ally_guard/named_paladin6": lambda: bystanders.check_auras(
            [pal6], [_key(ally)], (_ref(pal6),)
        ),
        "ally_guard/named_devotion7": lambda: bystanders.check_auras(
            [dev7], [_key(ally)], (_ref(dev7),)
        ),
    }
    for name, call in cases.items():
        row(f"{tag}/{name}", call, expect.get(name, "executed"))


paths(C25, "c25", {})
# Earlier binding: the same subjects on recorded C24 (selected C24).
select(C24_RELEASE)
paths(
    C24,
    "c24",
    {
        k: "refused"
        for k in (
            "own_save/paladin6",
            "own_save/paladin18_expansion",
            "no_save_hit/devotion7_charmed",
            "no_save_hit/courage10_frightened",
            "relentless_style_save/raging_berserker_charmed_save",
            "mindless/raging_immune",
            "mindless/rage_entry_ends_charmed",
            "ally_guard/named_paladin6",
            "ally_guard/named_devotion7",
        )
    },
)
# The preview binding while C24 stays the certified release: a reader reached
# outside a certified operation must refuse it (another release).
paths(C25, "c25-binding-c24-selected", {})
for name in list(ROWS):
    if name.startswith("c25-binding-c24-selected/"):
        ROWS[name]["expected"] = "refused"
        ROWS[name]["as_expected"] = "refused" in ROWS[name]
        ROWS[name]["note"] = "outside an operation, nothing checks the release"
# C24 rows the existing guards never reached (no aura recorded on C24 here):
for name in (
    "c24/ally_save/covered_by_paladin6",
    "c24/no_save_hit/ally_covered_by_devotion7",
    "c24/suppression/charmed_ally_under_devotion7",
    "c24/death_save/ally_covered_by_paladin6",
):
    r = ROWS[name]
    e = r.get("executed")
    r["expected"] = "not executed (no bonus, not immune, not suppressed)"
    r["as_expected"] = (
        e is False or e is None or (isinstance(e, dict) and not e.get("aura"))
    )
    r["note"] = (
        "on C24 the ally reader executes nothing; the operation's guard "
        "(bystanders.check_auras) refuses a named holder before it"
    )

# -- override controls on C25: each feature record, exact payload kept ---------------

select(C25_RELEASE)
for key, (component, _) in auras.SHAPES.items():
    over = overridden(C25, key, component)
    gone = stripped(C25, key, component)
    paths(over, f"override:{key}", {})
    paths(gone, f"removed:{key}", {})
# An override executes nothing: wherever a path reads the overridden record, the
# expectation is a refusal (certify_template's admission).
READS = {
    auras.PROTECTION: (
        "own_save/",
        "ally_save/",
        "no_save_hit/",
        "suppression/",
        "death_save/",
        "ally_guard/",
    ),
    auras.EXPANSION: ("own_save/paladin18",),
    auras.COURAGE: ("no_save_hit/courage10",),
    auras.DEVOTION: (
        "no_save_hit/devotion7",
        "no_save_hit/ally_covered",
        "suppression/",
        "ally_guard/named_devotion7",
    ),
    auras.MINDLESS_RAGE: ("relentless_style_save/", "mindless/"),
}
for key, prefixes in READS.items():
    for tag in (f"override:{key}", f"removed:{key}"):
        for name in [n for n in ROWS if n.startswith(tag + "/")]:
            rest = name[len(tag) + 1 :]
            if any(rest.startswith(p) for p in prefixes):
                r = ROWS[name]
                if tag.startswith("override"):
                    r["expected"] = "refused"
                    r["as_expected"] = "refused" in r
                else:
                    # Removed: the reader sees it untyped; refused, or it no
                    # longer executes the feature (no bonus, not immune).
                    e = r.get("executed")
                    r["expected"] = "refused or not executed"
                    r["as_expected"] = (
                        "refused" in r
                        or e in (False, None)
                        or (
                            isinstance(e, dict)
                            and not e.get("aura")
                            and not e.get("cleared")
                            and not e.get("bonus")
                        )
                    )

# An ally's reader may leave an uncertified holder's aura unexecuted (no
# bonus, not immune) when the operation's guard refuses that named holder
# before any die: the pair is the admission.
ALLY = {
    "ally_save/covered_by_paladin6": "ally_guard/named_paladin6",
    "death_save/ally_covered_by_paladin6": "ally_guard/named_paladin6",
    "no_save_hit/ally_covered_by_devotion7": "ally_guard/named_devotion7",
    "suppression/charmed_ally_under_devotion7": "ally_guard/named_devotion7",
}
for name, r in ROWS.items():
    tag, _, rest = name.partition("/")
    if rest in ALLY and r["expected"] == "refused" and "refused" not in r:
        e = r.get("executed")
        unexecuted = e in (False, None) or (isinstance(e, dict) and not e.get("aura"))
        r["expected"] = "refused, or not executed with the guard refusing"
        r["as_expected"] = unexecuted and "refused" in ROWS[f"{tag}/{ALLY[rest]}"]

select(C24_RELEASE)
gaps = sorted(n for n, r in ROWS.items() if not r["as_expected"])
evidence = {
    "head_sandbox": str(HEAD.relative_to(REPO).as_posix()),
    "preview_sha256": PREVIEW_SHA256,
    "c24_projection": str(C24_RELEASE[2]),
    "c25_preview_projection": str(C25_RELEASE[2]),
    "runtime_sha256": {
        rel: hashlib.sha256((HEAD / "afterworlds" / rel).read_bytes()).hexdigest()
        for rel in (
            "pipeline/rpg/auras.py",
            "pipeline/rpg/inspiration.py",
            "pipeline/rpg/capability.py",
            "pipeline/rpg/saves.py",
            "pipeline/rpg/conditions.py",
            "pipeline/rpg/defense.py",
            "pipeline/rpg/rage.py",
            "pipeline/rpg/lifecycle.py",
        )
    },
    "rows": ROWS,
    "not_as_expected": gaps,
}
OUT.write_text(
    json.dumps(evidence, indent=1, sort_keys=True, default=str) + "\n",
    "utf-8",
    newline="\n",
)
print(OUT.name, hashlib.sha256(OUT.read_bytes()).hexdigest())
print("rows:", len(ROWS), "not as expected:", len(gaps))
for n in gaps:
    r = ROWS[n]
    print(
        " ",
        n,
        "->",
        r.get("refused") or r.get("executed"),
        "|",
        (r.get("detail") or "")[:90],
    )
