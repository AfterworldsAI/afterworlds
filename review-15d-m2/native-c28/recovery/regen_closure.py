"""Reproduce movement-closure and reference-closure at their C27 anchors (#231 M2).

REVIEW MATERIAL ONLY; records nothing. The flight rules (Flying, Fly Speed,
Hover) bind in these two batches, and C28 needs each touched batch's accepted
proposal at its recorded C27 anchor. Neither is on a committed path. This
follows ``review-15d-m2/recovery-c28/regen_rebind.py`` (the C23 method), with
one addition for the chunk ids its map lacks:

* the input is the batch's single ``accept_proposal`` step in the tracked
  release-order ``live-chain.json``: the tracked
  ``issue-5d-<batch>-REGEN-3fe24ff6-PROPOSAL.json``, pinned by digest;
* ``recovery-c28/rebind-map.json`` (pinned) swaps the release binding and the
  chunk ids it holds;
* each chunk id it lacks (15 and 11) is paired through recorded C27 itself: the
  C27 prose binding of the same span, record, component and chunk offsets names
  the new chunk id. A binding with no such C27 binding refuses.

The rebound proposal must have recorded C27's anchored identity and schema;
its rendering must equal the pinned digest and reload with
``load_proposal(expected_identity=anchor)``. Output goes to the git-ignored
``out/`` and is write-once. Reads tracked files only; opens no store. Run from
the repository root:

    python -I review-15d-m2/native-c28/recovery/regen_closure.py
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "src"))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.authoring import render  # noqa: E402
from afterworlds.ingestion.mechanical.models import ReleaseBinding  # noqa: E402
from afterworlds.ingestion.mechanical.proposal import (  # noqa: E402
    load_proposal,
    proposal_identity,
)

assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src")

NOTES = REPO / ".claude/review-notes"
MAP = REPO / "review-15d-m2/recovery-c28/rebind-map.json"
MAP_SHA256 = "2e5ce31a93e7fc2a1ab8dd2d7587fdb7338a2dfc4d710d2091abd14a0b31857c"  # noqa: E501  # pragma: allowlist secret
CHAIN = NOTES / "issue-5c-release-order-candidate/chain/live-chain.json"
C27 = REPO / (
    "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
C27_SHA256 = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # noqa: E501  # pragma: allowlist secret
OUT = HERE / "out"
#: Per batch: the tracked pre-rebind file, its digest, the C27-joined chunk
#: count, and the recovered rendering's digest (this recovery's first run).
PINS = {
    "reference-closure": (
        "issue-5d-reference-closure-REGEN-3fe24ff6-PROPOSAL.json",
        "916ebb077ff54b30a01b6edd73225a2e434c4840546b37fd4d2c7c8ea89e60fe",  # noqa: E501  # pragma: allowlist secret
        15,
        "14cf46bf3f9abb755c938653965fae5f2c41f06295dd5b7ec319b0d0bf4f3b75",  # noqa: E501  # pragma: allowlist secret
    ),
    "movement-closure": (
        "issue-5d-movement-closure-REGEN-3fe24ff6-PROPOSAL.json",
        "c8d55fdd5997fc54ce3627d975c48e570c1ad461be00ce461e0dc215631fe05d",  # noqa: E501  # pragma: allowlist secret
        11,
        "db162c5e84ae542bc376e365b978d058e79bf74e4c1eecf76e67d269a77c7dd3",  # noqa: E501  # pragma: allowlist secret
    ),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: object, why: str) -> None:
    if not ok:
        raise SystemExit(f"RECOVERY REFUSED: {why}")


def out_path(batch: str) -> Path:
    return OUT / f"{batch}-RECOVERED-8781d4e0-a3b-PROPOSAL.json"


def rebind(
    x: Any, chunk: dict[str, str], old: ReleaseBinding, new: ReleaseBinding
) -> Any:
    """As ``RECORD.py``'s ``rebind``: binding and chunk ids swapped."""
    if isinstance(x, ReleaseBinding):
        need(x == old, f"unexpected binding {x}")
        return new
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        changes = {}
        for f in dataclasses.fields(x):
            if not f.init:
                continue
            v = getattr(x, f.name)
            nv = rebind(v, chunk, old, new)
            if nv is not v:
                changes[f.name] = nv
        return dataclasses.replace(x, **changes) if changes else x
    if type(x) in (tuple, list):
        out = [rebind(v, chunk, old, new) for v in x]
        same = all(a is b for a, b in zip(out, x, strict=True))
        return x if same else type(x)(out)
    if type(x) is dict:
        return {
            rebind(k, chunk, old, new): rebind(v, chunk, old, new) for k, v in x.items()
        }
    if type(x) is str and x in chunk:
        return chunk[x]
    return x


def main() -> dict[str, Any]:
    raw = MAP.read_bytes()
    need(sha(raw) == MAP_SHA256, "rebind-map.json differs from its pin")
    c27_raw = C27.read_bytes()
    need(sha(c27_raw) == C27_SHA256, "recorded C27 differs from its pin")
    m = json.loads(raw)
    c27 = json.loads(c27_raw)
    old, new = ReleaseBinding(**m["old_binding"]), ReleaseBinding(**m["new_binding"])
    c27_chunk = {
        (
            b["span_id"],
            b["record_key"],
            b["component_key"],
            b["chunk_char_start"],
            b["chunk_char_end"],
        ): b["chunk_id"]
        for b in c27["representation"]["prose_bindings"]
    }
    anchors = {a["batch_id"]: a for a in c27["acceptance"]["schema_anchors"]}
    chain = json.loads(CHAIN.read_text("utf-8"))
    report: dict[str, Any] = {"rebind_map_sha256": MAP_SHA256, "batches": {}}
    OUT.mkdir(exist_ok=True)
    for batch, (name, pre_sha, joins, rendered_sha) in PINS.items():
        pre = NOTES / name
        pre_raw = pre.read_bytes()
        need(sha(pre_raw) == pre_sha, f"{name} differs from its pin")
        chunk: dict[str, str] = dict(m["chunk_ids"])
        joined = 0
        for b in json.loads(pre_raw)["proposed_representation"]["prose_bindings"]:
            if b["chunk_id"] in chunk:
                continue
            key = (
                b["span_id"],
                b["record_key"],
                b["component_key"],
                b["chunk_char_start"],
                b["chunk_char_end"],
            )
            need(key in c27_chunk, f"{batch}: {key} has no C27 binding")
            if c27_chunk[key] != b["chunk_id"]:
                need(
                    chunk.setdefault(b["chunk_id"], c27_chunk[key]) == c27_chunk[key],
                    f"{batch}: chunk {b['chunk_id']} pairs two ways",
                )
                joined += 1
        need(joined == joins, f"{batch}: joined {joined} chunk ids, pinned {joins}")
        need(not set(chunk) & set(chunk.values()), f"{batch}: chunk map is not a swap")

        proposal = load_proposal(pre)
        steps = [
            s["proposal_identity"]
            for s in chain
            if s.get("fn") == "accept_proposal" and s.get("batch_id") == batch
        ]
        need(steps == [proposal_identity(proposal)], f"{batch} chain step")
        rebound = rebind(proposal, chunk, old, new)
        anchor = anchors[batch]
        need(proposal_identity(rebound) == anchor["proposal_identity"], f"{batch} id")
        need(rebound.schema_version == anchor["schema_version"], f"{batch} schema")
        data = render(rebound).encode("utf-8")
        need(sha(data) == rendered_sha, f"{batch} rendering {sha(data)} != pin")
        path = out_path(batch)
        if path.exists():
            need(path.read_bytes() == data, f"{path.name} differs from this run")
        else:
            path.write_bytes(data)
        back = load_proposal(path, expected_identity=anchor["proposal_identity"])
        need(render(back).encode("utf-8") == data, f"{batch} re-render")
        report["batches"][batch] = {
            "pre_rebind": name,
            "pre_rebind_sha256": pre_sha,
            "pre_rebind_identity": steps[0],
            "c27_joined_chunk_ids": joined,
            "identity": anchor["proposal_identity"],
            "schema": anchor["schema_version"],
            "rendered_sha256": rendered_sha,
        }
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
    print("RECOVERY REPRODUCED")
