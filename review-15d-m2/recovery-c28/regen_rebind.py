"""Reproduce C28's recoverable accepted proposals from tracked inputs (#231 M2).

The native C28 build needs every touched batch's accepted proposal at its C27
anchor. Two of them, ``conditions-pilot`` and ``core-play-dependencies``, exist
on no committed path. Each is reproduced here from tracked files only, with no
pickle and no private store, by the C23 recovery method
(``review-15d-m1/recording-c23/recovery/regen_rebind.py``):

* the tracked pre-rebind proposal under ``.claude/review-notes``, pinned by
  digest. Its identity is the batch's single ``accept_proposal`` step in the
  tracked release-order ``live-chain.json``;
* ``rebind-map.json`` (pinned): the release-binding swap and the chunk-id
  pairs those proposals carry. The map holds identifiers only. Its new binding
  must equal the tracked release-order receipt's, and both bindings must
  agree with the tracked ``releases/{old,new}/identity.json``;
* ``rebind``: the same function as the tracked
  ``issue-5c-release-order-recording/RECORD.py``, with the map in place of
  the private stores.

Each rebound proposal must have recorded C27's anchored identity and schema.
Its rendering must equal the pinned digest and reload with
``load_proposal(expected_identity=anchor)``. Output goes to the git-ignored
``out/`` and is write-once: an existing file must already hold the same bytes.
Run from the repository root:

    python review-15d-m2/recovery-c28/regen_rebind.py
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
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
MAP = HERE / "rebind-map.json"
MAP_SHA256 = "2e5ce31a93e7fc2a1ab8dd2d7587fdb7338a2dfc4d710d2091abd14a0b31857c"  # noqa: E501  # pragma: allowlist secret
RECEIPT = NOTES / "issue-5c-release-order-recording/owner-acceptance.json"
IDENTITY = NOTES / "issue-5c-release-order-candidate/releases/{}/identity.json"
CHAIN = NOTES / "issue-5c-release-order-candidate/chain/live-chain.json"
C27 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
C27_SHA256 = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # noqa: E501  # pragma: allowlist secret
OUT = HERE / "out"
#: Per batch: the tracked pre-rebind file, its digest, and the recovered
#: rendering's digest.
PINS = {
    "conditions-pilot": (
        "issue-5d-conditions-pilot-REGEN-3fe24ff6-PROPOSAL.json",
        "f142f4886af7d006b3a993839aedd04f23d5b528812e9cd40e32d8734959ac71",  # noqa: E501  # pragma: allowlist secret
        "c1929b0a3a341ca84f1d5f4c5f7de3b9bcb0afb38e52edf92c4c464d5dc865d7",  # noqa: E501  # pragma: allowlist secret
    ),
    "core-play-dependencies": (
        "issue-5d-core-play-dependencies-playing-the-game-atoms-PROPOSAL.json",
        "7a2344959a133319b60d720b7eab9d407c5c34907b5c585952a969bec510d210",  # noqa: E501  # pragma: allowlist secret
        "6fcf0bce229b81a18451bd3093b6c972c118aaa8b50d65056b3b2e22b1cfc4be",  # noqa: E501  # pragma: allowlist secret
    ),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(ok: object, why: str) -> None:
    if not ok:
        raise SystemExit(f"RECOVERY REFUSED: {why}")


def out_path(batch: str) -> Path:
    return OUT / f"{batch}-RECOVERED-8781d4e0-a3b-PROPOSAL.json"


def main() -> dict[str, Any]:
    raw = MAP.read_bytes()
    need(sha(raw) == MAP_SHA256, "rebind-map.json differs from its pin")
    need(sha(C27.read_bytes()) == C27_SHA256, "recorded C27 differs from its pin")
    m = json.loads(raw)
    old, new = ReleaseBinding(**m["old_binding"]), ReleaseBinding(**m["new_binding"])
    receipt = json.loads(RECEIPT.read_text("utf-8"))
    need(dataclasses.asdict(new) == receipt["binding"], "new binding != receipt")
    for which, b in (("old", old), ("new", new)):
        ident = json.loads(Path(str(IDENTITY).format(which)).read_text("utf-8"))
        shared = {k: v for k, v in dataclasses.asdict(b).items() if k in ident}
        need(shared and all(ident[k] == v for k, v in shared.items()), which)
    chunk: dict[str, str] = m["chunk_ids"]
    need(not set(chunk) & set(chunk.values()), "chunk map is not a swap")
    swapped: Counter[str] = Counter()

    def rebind(x: Any) -> Any:
        """As ``RECORD.py``'s ``rebind``: binding and chunk ids swapped."""
        if isinstance(x, ReleaseBinding):
            need(x == old, f"unexpected binding {x}")
            swapped["release_binding"] += 1
            return new
        if dataclasses.is_dataclass(x) and not isinstance(x, type):
            changes = {}
            for f in dataclasses.fields(x):
                if not f.init:
                    continue
                v = getattr(x, f.name)
                nv = rebind(v)
                if nv is not v:
                    changes[f.name] = nv
            return dataclasses.replace(x, **changes) if changes else x
        if type(x) in (tuple, list):
            out = [rebind(v) for v in x]
            return (
                x if all(a is b for a, b in zip(out, x, strict=True)) else type(x)(out)
            )
        if type(x) is dict:
            return {rebind(k): rebind(v) for k, v in x.items()}
        if type(x) is str and x in chunk:
            swapped["chunk_id"] += 1
            return chunk[x]
        return x

    anchors = {
        a["batch_id"]: a
        for a in json.loads(C27.read_text("utf-8"))["acceptance"]["schema_anchors"]
    }
    chain = json.loads(CHAIN.read_text("utf-8"))
    report: dict[str, Any] = {"rebind_map_sha256": MAP_SHA256, "batches": {}}
    OUT.mkdir(exist_ok=True)
    for batch, (name, pre_sha, rendered_sha) in PINS.items():
        pre = NOTES / name
        need(sha(pre.read_bytes()) == pre_sha, f"{name} differs from its pin")
        proposal = load_proposal(pre)
        steps = [
            s["proposal_identity"]
            for s in chain
            if s.get("fn") == "accept_proposal" and s.get("batch_id") == batch
        ]
        need(steps == [proposal_identity(proposal)], f"{batch} chain step")
        swapped.clear()
        rebound = rebind(proposal)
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
            "identity": anchor["proposal_identity"],
            "schema": anchor["schema_version"],
            "rendered_sha256": rendered_sha,
            "swapped": dict(swapped),
        }
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
    print("RECOVERY REPRODUCED")
