"""Reproduce the C23 recovered accepted proposals from tracked inputs (#231).

The accepted ``actions-pilot``, ``class-option-catalogues`` and
``rules-glossary-completion`` proposals that recorded C22 anchors exist on no
committed path. Each is reproduced here from tracked files only, with no pickle
and no private store:

* the tracked pre-rebind proposal
  ``.claude/review-notes/issue-5d-<batch>-REGEN-3fe24ff6-PROPOSAL.json``,
  pinned by digest;
* ``rebind-map.json`` (pinned): the release-binding swap and the chunk-id
  pairs those proposals carry. The map holds identifiers only. Its new binding
  must equal the tracked release-order receipt's, and both bindings must
  agree with the tracked ``releases/{old,new}/identity.json``;
* ``rebind``: the same function as the tracked
  ``issue-5c-release-order-recording/RECORD.py``, with the map in place of
  the private stores.

Each rebound proposal must have recorded C22's anchored identity and schema.
Its rendering must equal the pinned digest and reload with
``load_proposal(expected_identity=anchor)``. Output goes to the git-ignored
``out/`` and is write-once: an existing file must already hold the same bytes.
Run from the repository root:

    python review-15d-m1/recording-c23/recovery/regen_rebind.py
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
MAP = HERE / "rebind-map.json"
MAP_SHA256 = "b55cfd03eb99472419b683ef3ee8056591f8e1ccb3fad2e08583dc1fe47d2832"
RECEIPT = NOTES / "issue-5c-release-order-recording/owner-acceptance.json"
IDENTITY = NOTES / "issue-5c-release-order-candidate/releases/{}/identity.json"
C22 = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles"
    / "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
)
C22_SHA256 = "294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26"  # noqa: E501  # pragma: allowlist secret
OUT = HERE / "out"
#: Per batch: the tracked REGEN digest, and the recovered rendering's digest.
PINS = {
    "actions-pilot": (
        "52e27e59cbd577fa504fa7cc7d5cd880bbc9a4662a581d03e55d7d57bd183186",  # noqa: E501  # pragma: allowlist secret
        "be243936b025d7dda8ef60c13e6e8c1f9940dda03963adb31f1ff15139291ff6",  # noqa: E501  # pragma: allowlist secret
    ),
    "class-option-catalogues": (
        "64e4b9fc3094a620fdacc9795757a3abf156793c874a0fd109cfd0ca5017f695",  # noqa: E501  # pragma: allowlist secret
        "b4f6f226b013c9271d59afa4247bc021ba5a591cce88353185a58c0ffcb6884d",  # noqa: E501  # pragma: allowlist secret
    ),
    "rules-glossary-completion": (
        "f16160d9523e2b43a3c2eb310104849e6a758c88d566683c90dbb579155aa473",  # noqa: E501  # pragma: allowlist secret
        "d184f15cfbe9e2d30fdc611f5030527d9e8c31261273842babd5f71a9ce9b2ec",  # noqa: E501  # pragma: allowlist secret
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
    need(sha(C22.read_bytes()) == C22_SHA256, "recorded C22 differs from its pin")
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
        for a in json.loads(C22.read_text("utf-8"))["acceptance"]["schema_anchors"]
    }
    report: dict[str, Any] = {"rebind_map_sha256": MAP_SHA256, "batches": {}}
    OUT.mkdir(exist_ok=True)
    for batch, (regen_sha, rendered_sha) in PINS.items():
        regen = NOTES / f"issue-5d-{batch}-REGEN-3fe24ff6-PROPOSAL.json"
        need(sha(regen.read_bytes()) == regen_sha, f"{regen.name} differs from its pin")
        swapped.clear()
        rebound = rebind(load_proposal(regen))
        anchor = anchors[batch]
        need(proposal_identity(rebound) == anchor["proposal_identity"], f"{batch} id")
        need(rebound.schema_version == anchor["schema_version"], f"{batch} schema")
        data = render(rebound).encode("utf-8")
        need(sha(data) == rendered_sha, f"{batch} rendering differs from its pin")
        path = out_path(batch)
        if path.exists():
            need(path.read_bytes() == data, f"{path.name} differs from this run")
        else:
            path.write_bytes(data)
        back = load_proposal(path, expected_identity=anchor["proposal_identity"])
        need(render(back).encode("utf-8") == data, f"{batch} re-render")
        report["batches"][batch] = {
            "regen_sha256": regen_sha,
            "identity": anchor["proposal_identity"],
            "schema": anchor["schema_version"],
            "rendered_sha256": rendered_sha,
            "swapped": dict(swapped),
        }
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
    print("RECOVERY REPRODUCED")
