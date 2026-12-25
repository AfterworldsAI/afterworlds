"""What selecting C27 would move, on the native C27 PREVIEW (#231 M1).

Review evidence for the recording peer and Codex; it records, accepts, selects
and publishes nothing. C27 is schema 39, which imports only in a sandbox (a
copy of ``src`` with ``native-c27/schema39.patch``); shared ``src`` stays on
schema 38. Both sides are read through the sandbox, whose ``capability.py``
must equal this tree's (so the pins read are the head's):

* every executable operation's governing entries and fingerprint, recorded
  C26 (committed file, lifted 38 -> 39 on load) against C27 (``contest`` with
  S1 in memory on both); each fall set and the award set;
* the components whose schema id moved (must be C27's nine);
* the records whose :func:`certify_template` digest moved (must be C27's
  eight) and whether any C26 digest of them is stored under ``src/`` or
  ``tests/`` (a stale pin the selection would break);
* the carriers of each schema-39 family (must be exactly the native27 table:
  seven Parry, one Burst, one Reactive), the runtime's hold tables to match;
* C26's projection derived under schema 39 (must still be ``e2a302e9``: the
  lift may not re-identify a bound story), and C27's projection.

It writes its JSON first, then refuses unless every one of those holds and no
operation, fall or award fingerprint moves (the data moves no pin; any pin
that moves does so with the code, ``governing_components.py``). Preview mode
requires ``CERTIFIED_RELEASE`` to be C26's; ``--oracle PATH`` reads a
recorded C27 instead and requires it to be C27's (after the selection). Run
from the repository root (never writes bytecode into the sandbox):

    venv/Scripts/python.exe -I review-15d-m1/m1-c27-cert/recert/c27_preview_delta.py \
        review-15d-m1/native-c27/sandbox-src
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HEAD = Path(sys.argv[1]).resolve()
_ORACLE = sys.argv[sys.argv.index("--oracle") + 1] if "--oracle" in sys.argv else None
OUT = HERE / ("c27-recorded-delta.json" if _ORACLE else "c27-preview-delta.json")
C27 = (
    Path(_ORACLE).resolve()
    if _ORACLE
    else REPO
    / "review-15d-m1/native-c27/preview/srd-5-2-1-corpus-8781d4e0-a3b-c27-PREVIEW.json"
)
#: ``native27-full.log``: "preview written e68703b4…".
PREVIEW_SHA256 = "e68703b42d60ffa6941b5d65743b8d025cf3f90750b921a5ca37cd6dbba907f1"  # noqa: E501  # pragma: allowlist secret
C26_ORACLE = "afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c26.json"  # noqa: E501
C26_SHA256 = "66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440"  # noqa: E501  # pragma: allowlist secret
C26_PROJECTION = "e2a302e9-ace9-542f-93cb-ba29ed6a16ca"
M = "monsters."
#: ``native27.md``: (record, component) -> family.
C27_FACTS: dict[tuple[str, str], str] = {
    **{
        (M + r, "reactions"): "creature_hit_armor_class_reaction"
        for r in (
            "bandits.bandit_captain",
            "erinyes.erinyes",
            "gladiator.gladiator",
            "knight.knight",
            "marilith.marilith",
            "noble.noble",
            "warriors.veteran_warrior",
        )
    },
    (M + "sphinxes.sphinx_of_wonder", "reactions"): "creature_roll_bonus_reaction",
    (M + "marilith.marilith", "traits"): "creature_reaction_allowance",
}
C27_COMPONENTS = sorted(f"{r}/{c}" for r, c in C27_FACTS)
C27_RECORDS = sorted({r for r, _ in C27_FACTS})
FAMILIES = sorted(set(C27_FACTS.values()))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(rows: list[list[str]]) -> str:
    return sha(json.dumps(rows, separators=(",", ":")).encode("utf-8"))


def stored_anywhere(digests: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {d: [] for d in digests}
    for top in ("src", "tests"):
        for p in sorted((REPO / top).rglob("*")):
            if p.suffix in (".py", ".json", ".md", ".ts") and p.is_file():
                text = p.read_text("utf-8", errors="replace")
                for d in digests:
                    if d in text:
                        hits[d].append(p.relative_to(REPO).as_posix())
    return hits


def runtime_tables() -> dict[str, list[str]]:
    """The working tree's hold tables (``hit_reactions.OWN`` Parry rows,
    ``EVERY_TURN``, ``burst.TEMPLATES``), read as text: the sandbox may hold
    another revision of those modules, and both cannot import in one process.
    shortcut: regexes on the current source shape; rewrite if peers restyle."""
    rpg = REPO / "src/afterworlds/pipeline/rpg"
    hit = (rpg / "hit_reactions.py").read_text("utf-8")
    burst = (rpg / "burst.py").read_text("utf-8")
    parry = re.findall(r'_M \+ "([a-z_.]+)": _parry\(', hit)
    every = re.search(r"EVERY_TURN = frozenset\(\{([^}]*)\}\)", hit)
    sphinx = re.search(r'SPHINX_OF_WONDER = "([a-z_.]+)"', burst)
    templates = re.search(
        r"TEMPLATES: frozenset\[str\] = frozenset\(\{([^}]*)\}\)", burst
    )
    assert every and sphinx and templates, "the runtime tables moved: update"
    assert templates.group(1).strip() == "SPHINX_OF_WONDER", templates.group(1)
    return {
        "creature_hit_armor_class_reaction": sorted(M + p for p in parry),
        "creature_reaction_allowance": sorted(
            M + k for k in re.findall(r'_M \+ "([a-z_.]+)"', every.group(1))
        ),
        "creature_roll_bonus_reaction": [sphinx.group(1)],
    }


def main() -> None:  # noqa: C901, PLR0912, PLR0915 - one linear report
    sys.path[:0] = [str(HEAD), str(REPO)]
    import afterworlds

    assert Path(afterworlds.__file__).resolve().is_relative_to(HEAD)
    shared = (REPO / "src/afterworlds/pipeline/rpg/capability.py").read_bytes()
    assert (
        HEAD / "afterworlds/pipeline/rpg/capability.py"
    ).read_bytes() == shared, (
        "rebuild the sandbox: its capability.py differs from this tree's"
    )
    c27_sha = sha(C27.read_bytes())
    assert _ORACLE or c27_sha == PREVIEW_SHA256, c27_sha
    c26_path = HEAD / C26_ORACLE
    c26_sha = sha(c26_path.read_bytes())
    assert c26_sha == C26_SHA256, c26_sha
    assert c26_path.read_bytes() == (REPO / "src" / C26_ORACLE).read_bytes()
    from afterworlds.ingestion.mechanical.oracle import load_accepted_inputs
    from afterworlds.pipeline.rpg import capability as head
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from tests.services.dnd5e_state.builders import index_for, s1_entry

    c26, c27 = load_accepted_inputs(c26_path), load_accepted_inputs(C27)
    old, new = index_for(c26), index_for(c27)
    old_s1, new_s1 = index_for(c26, (s1_entry(),)), index_for(c27, (s1_entry(),))
    ob, nb = old.binding, new.binding
    found: list[str] = []
    if str(ob.mechanical_projection_uuid) != C26_PROJECTION:
        found.append(f"C26 re-identifies under schema 39: {ob}")
    if (ob.package_uuid, ob.release_version) != (nb.package_uuid, nb.release_version):
        found.append("C27 is another package or release version")
    certified = new if _ORACLE else old
    if tuple(map(str, head.CERTIFIED_RELEASE)) != (
        str(certified.binding.package_uuid),
        certified.binding.release_version,
        str(certified.binding.mechanical_projection_uuid),
    ):
        found.append("CERTIFIED_RELEASE is not the release this run certifies")

    def rows(ix: Any, governing: Any) -> list[list[str]]:
        out = []
        for record, component in governing:
            c = ix.component(record, component)
            assert c is not None, (record, component)
            out.append([record, component, component_schema_id(c)])
        return sorted(out)

    from afterworlds.ingestion.mechanical.oracle import oracle_identity

    evidence: dict[str, Any] = {
        "c26_oracle_identity": oracle_identity(c26.oracle),
        "c27_oracle_identity": oracle_identity(c27.oracle),
        "c27_oracle": C27.relative_to(REPO).as_posix(),
        "c27_oracle_sha256": c27_sha,
        "c26_oracle_sha256": c26_sha,
        "c26_projection_under_schema_39": str(ob.mechanical_projection_uuid),
        "c27_projection": str(nb.mechanical_projection_uuid),
        "certified_release_on_selection": [
            str(nb.package_uuid),
            nb.release_version,
            str(nb.mechanical_projection_uuid),
        ],
        "versions": {
            "manifest": head.MANIFEST_VERSION,
            "adapter": head.ADAPTER_VERSION,
        },
        "operations": {},
        "fall_rules": {},
    }
    moved: list[str] = []
    mismatched: list[str] = []
    for operation, capability in head.MANIFEST.items():
        if capability.status is not head.CapabilityStatus.EXECUTABLE:
            continue
        s1 = operation is head.Operation.CONTEST
        a_ix, b_ix = (old_s1, new_s1) if s1 else (old, new)
        a = rows(a_ix, head._governing(a_ix, operation))
        b = rows(b_ix, head._governing(b_ix, operation))
        evidence["operations"][operation.value] = {
            "c26": fingerprint(a),
            "c27": fingerprint(b),
            "pin": capability.fingerprint,
            "changed": sorted({tuple(r) for r in a} ^ {tuple(r) for r in b}),
        }
        if a != b:
            moved.append(operation.value)
        if fingerprint(b) != capability.fingerprint:
            mismatched.append(operation.value)
    for rules in head.FALL_RULES:
        a = rows(old, head.fall_governing(old, rules))
        b = rows(new, head.fall_governing(new, rules))
        evidence["fall_rules"][rules] = {
            "c26": fingerprint(a),
            "c27": fingerprint(b),
            "pin": head.FALL_FINGERPRINTS[rules],
        }
        if a != b:
            moved.append(f"fall:{rules}")
        if fingerprint(b) != head.FALL_FINGERPRINTS[rules]:
            mismatched.append(f"fall:{rules}")
    a, b = rows(old, head.AWARD_RULES), rows(new, head.AWARD_RULES)
    evidence["award_rules"] = {
        "c26": fingerprint(a),
        "c27": fingerprint(b),
        "pin": head.AWARD_FINGERPRINT,
    }
    if a != b:
        moved.append("award")
    if fingerprint(b) != head.AWARD_FINGERPRINT:
        mismatched.append("award")
    if new.records.keys() != old.records.keys():
        found.append("C27 adds or drops a record")
    changed = sorted(
        f"{k}/{c.semantic_key}"
        for k, r in new.records.items()
        for c in r.components
        if (x := old.component(k, c.semantic_key)) is None
        or component_schema_id(x) != component_schema_id(c)
    )
    templates = sorted(
        k
        for k in new.records
        if head.certify_template(new, k) != head.certify_template(old, k)
    )
    old_digests = {k: head.certify_template(old, k) for k in templates}
    stored = stored_anywhere(sorted(set(old_digests.values())))
    carriers: dict[str, list[str]] = {f: [] for f in FAMILIES}
    for k, r in new.records.items():
        for c in r.components:
            for ef in c.facts:
                fam = getattr(getattr(type(ef.fact), "FAMILY", None), "value", None)
                if fam in carriers:
                    carriers[fam].append(f"{k}/{c.semantic_key}")
    evidence["components_changed"] = changed
    evidence["family_carriers"] = {f: sorted(v) for f, v in carriers.items()}
    evidence["record_templates_digest_moved"] = {
        k: {
            "c26": old_digests[k],
            "c27": head.certify_template(new, k),
            "c26_digest_stored_in": stored[old_digests[k]],
        }
        for k in templates
    }
    evidence["fingerprints_moved"] = sorted(moved)
    evidence["pins_differing_on_c27"] = sorted(mismatched)
    OUT.write_text(
        json.dumps(evidence, indent=1, sort_keys=True) + "\n", "utf-8", newline="\n"
    )
    print(OUT.name, sha(OUT.read_bytes()))
    print("C26 projection under schema 39:", ob.mechanical_projection_uuid)
    print("C27 projection:", nb.mechanical_projection_uuid)
    print("operation/fall/award fingerprints moved C26 -> C27:", moved or "none")
    print("pins differing on C27:", mismatched or "none")
    print("components changed:", changed)
    print("templates whose digest moved:", templates)
    print("family carriers:", evidence["family_carriers"])
    if moved:
        found.append(f"fingerprints moved: {moved}")
    if mismatched:
        found.append(f"pins differ on C27: {mismatched}")
    if changed != C27_COMPONENTS:
        found.append(f"changed components are not C27's nine: {changed}")
    if templates != C27_RECORDS:
        found.append(f"moved template digests are not C27's eight: {templates}")
    want = {
        f: sorted(f"{r}/{c}" for (r, c), g in C27_FACTS.items() if g == f)
        for f in FAMILIES
    }
    if evidence["family_carriers"] != want:
        found.append("schema-39 family carriers are not native27's nine")
    tables = runtime_tables()
    evidence["runtime_holder_tables"] = tables
    print("runtime holder tables (working tree):", tables)
    by_family = {
        f: sorted({c.split("/")[0] for c in v})
        for f, v in evidence["family_carriers"].items()
    }
    if by_family != tables:
        found.append(f"family carriers differ from the runtime tables: {tables}")
    stale = {
        k: v["c26_digest_stored_in"]
        for k, v in evidence["record_templates_digest_moved"].items()
        if v["c26_digest_stored_in"]
    }
    if stale:
        found.append(f"C26 template digests stored in {stale}")
    if found:
        raise SystemExit("C27 DELTA REFUSED: " + "; ".join(found))
    print("c27 delta passed")


if __name__ == "__main__":
    main()
