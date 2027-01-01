"""CRD Issue 15d C29 -- the M2 C28 adapter selection snapshot (stdlib).

REVIEW MATERIAL ONLY: records, selects and publishes nothing; never writes
``src/``. The C28 check-in ``ec968d34`` carries recorded and selected C28 but
still the C27 adapter (``capability.py`` ``a048694a…``, ``CERTIFIED_RELEASE`` =
C27's projection). The M2 adapter that certifies C28 was uncommitted
working-tree code; this rebuilds it, as Codex diagnosed it, without the live
tree, for ``verify_c29_report.py --snapshot``:

    snapshot = export(ec968d34) + OVERLAY (the adapter files) + schema41.patch

    python -I review-15d-m2/native-c29/selection_snapshot.py build OVERLAY EMPTY_DIR
    python -I review-15d-m2/native-c29/selection_snapshot.py check OVERLAY DIR
    python -I review-15d-m2/native-c29/selection_snapshot.py capture SOURCE OVERLAY

* ``build`` exports ``ec968d34`` from git blobs, writes the overlay files,
  applies ``schema41.patch`` (the overlay may not touch its three files) and
  requires the pinned overlay, tree and capability digests below.
* ``check`` rebuilds in a temporary directory and requires DIR to be identical.
* ``capture`` records, from a directory holding ``afterworlds/``, every file
  that differs from ``ec968d34`` except the three schema-41 files. It refuses a
  deleted file. Write-once.

The overlay (``adapter-m2-overlay.json``, about 4 MB) is a required supplied
input kept outside git, like the prior renders: it was captured from Codex's
selection diagnostic copy ``.claude-pr/m2-scratch/selection29-local`` and is
held to ``OVERLAY_SHA256``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("c29_sandbox", HERE / "sandbox.py")
assert _spec and _spec.loader
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

#: The overlay Codex diagnosed and the snapshot it builds (89 files; 520 in the
#: snapshot, 92 differing from ``ec968d34``).
OVERLAY_SHA256 = "b9952bc3297c172d791825bae1ca50927adbcd51a19576f90156d025a4e95f86"  # noqa: E501  # pragma: allowlist secret
TREE_SHA256 = "d23b7d01764a4004f71df020e270ce611c228d461b3da8f02e979bd29c7b7591"  # noqa: E501  # pragma: allowlist secret
CAPABILITY_SHA256 = "addf274f02e7685adeaca7d7ef3029240410b93f706c89b6041918e9ba06aa9f"  # noqa: E501  # pragma: allowlist secret


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): sha(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def capture(source: Path, overlay: Path) -> None:
    head = sb.committed()
    have = {k: v for k, v in tree(source).items() if k.startswith("afterworlds/")}
    gone = sorted(k for k in head if k not in have)
    assert not gone, f"deleted in source: {gone[:5]}"
    for k in sb.FILES:
        assert have[k] in (sha(head[k]), sb.FILES[k]), f"{k} is neither 40 nor 41"
    files, eol_only = {}, []
    for k in sorted(have):
        if k in sb.FILES or have[k] == sha(head.get(k, b"\0")):
            continue
        data = (source / k).read_bytes()
        if k in head and data.replace(b"\r\n", b"\n") == head[k]:
            eol_only.append(k)  # checkout line endings only; the REV blob is kept
            continue
        text = data.decode("utf-8")  # CRLF files stay byte-exact as Codex ran them
        assert text.encode("utf-8") == data
        files[k] = {"sha256": sha(data), "text": text}
    doc = {
        "rev": sb.REV,
        "schema41_patch_sha256": sb.PATCH_SHA,
        "source": source.resolve().relative_to(REPO).as_posix(),
        "modified": sorted(k for k in files if k in head),
        "added": sorted(k for k in files if k not in head),
        "crlf_files": sorted(k for k, v in files.items() if "\r\n" in v["text"]),
        "line_ending_only_kept_at_rev": eol_only,
        "files": files,
    }
    with overlay.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
        f.write("\n")
    print("overlay", overlay.name, sha(overlay.read_bytes()), len(files), "files")


def build(overlay: Path, target: Path) -> dict[str, object]:
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    raw = overlay.read_bytes()
    assert sha(raw) == OVERLAY_SHA256, f"overlay is {sha(raw)}, not the pinned one"
    doc = json.loads(raw)
    assert doc["rev"] == sb.REV and doc["schema41_patch_sha256"] == sb.PATCH_SHA
    head = sb.committed()
    files = dict(head)
    for k, v in doc["files"].items():
        assert k not in sb.FILES, f"the overlay touches {k}"
        data = v["text"].encode("utf-8")
        assert sha(data) == v["sha256"], k
        files[k] = data
    patch = sb.PATCH.read_bytes()
    assert sha(patch) == sb.PATCH_SHA
    assert sorted(sb.apply(patch, files)) == sorted(sb.FILES)
    for k, data in files.items():
        path = target / k
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    built = tree(target)
    differ = sorted(k for k in built if built[k] != sha(head.get(k, b"\0")))
    assert all(built[k] == d for k, d in sb.FILES.items())
    assert differ == sorted({*doc["files"], *sb.FILES}), differ
    proof: dict[str, object] = {
        "rev": sb.REV,
        "overlay_sha256": sha(raw),
        "overlay_files": len(doc["files"]),
        "files": len(built),
        "differing_from_rev": len(differ),
        "capability_sha256": built["afterworlds/pipeline/rpg/capability.py"],
        "tree_sha256": sha(json.dumps(built, sort_keys=True).encode()),
    }
    assert proof["tree_sha256"] == TREE_SHA256, proof
    assert proof["capability_sha256"] == CAPABILITY_SHA256, proof
    return proof


def check(overlay: Path, have: Path) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        proof = build(overlay, Path(tmp) / "fresh")
        fresh = tree(Path(tmp) / "fresh")
    got = tree(have)
    differ = sorted(k for k in fresh.keys() | got.keys() if fresh.get(k) != got.get(k))
    assert not differ, differ[:10]
    return {**proof, "identical_to_a_fresh_build": True}


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or [""]
    if cmd == "capture" and len(rest) == 2:
        capture(Path(rest[0]).resolve(), Path(rest[1]).resolve())
    elif cmd == "build" and len(rest) == 2:
        print(json.dumps(build(Path(rest[0]), Path(rest[1]).resolve()), indent=1))
    elif cmd == "check" and len(rest) == 2:
        print(json.dumps(check(Path(rest[0]), Path(rest[1]).resolve()), indent=1))
    else:
        raise SystemExit(__doc__)
