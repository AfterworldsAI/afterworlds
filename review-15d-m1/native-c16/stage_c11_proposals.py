"""CRD Issue 15d C16 -- stage the accepted C11 proposals of three creature
batches (REVIEW MATERIAL ONLY; writes only under the git-ignored ``preview/``).

``spell-descriptions``, ``magic-items`` and ``animals`` were last recorded in
C11 (schema 24). Their rendered C11 proposals are pinned in
``../recording-c11/record_successor.py`` but no copy survives on disk. This
script rebuilds them with the C11 packet's own committed builder, unchanged,
from the C11 packet's own commit, and keeps them only if each rendered file
equals its pinned digest:

1. ``export``: every file of commit ``e7594a3a`` (the C11 packet) is written
   from git's object store into ``preview/c11-export/`` -- a clean tree, as
   ``git archive`` would give;
2. ``render`` (run by step 1 as a separate process inside that tree): the
   C11 builder's ``private_inputs`` and ``build`` run on the C11 private
   inputs (``--inputs``: the C10 proposals, release store and scripts, each
   digest-checked by the builder), and each batch's proposal is rendered.
   The acceptance chain is not run; nothing is accepted.

    python review-15d-m1/native-c16/stage_c11_proposals.py --inputs C11_INPUTS
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMIT = "e7594a3a"
EXPORT = HERE / "preview/c11-export"
OUT = HERE / "preview/inputs/proposals"
#: The C11 recording's pins (``../recording-c11/record_successor.py``).
WANT = {
    "spell-descriptions": "397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1",  # noqa: E501  # pragma: allowlist secret
    "animals": "26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c",  # noqa: E501  # pragma: allowlist secret
}


def export(repo: Path) -> None:
    names = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "-z", "--name-only", COMMIT],
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    for raw in filter(None, names):
        rel = raw.decode("utf-8")
        data = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "blob", f"{COMMIT}:{rel}"],
            check=True,
            capture_output=True,
        ).stdout
        path = EXPORT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            assert path.read_bytes() == data, rel
        else:
            path.write_bytes(data)


def render(inputs: Path) -> None:
    """Runs inside the export, so the builder imports the export's ``src``."""
    import importlib.util

    builder = EXPORT / "review-15d-m1/native-c11/build_c11_preview.py"
    spec = importlib.util.spec_from_file_location("build_c11_preview", builder)
    assert spec and spec.loader
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)  # asserts its afterworlds is the export's src
    assert b.AFTERWORLDS_FILE.is_relative_to(EXPORT / "src"), b.AFTERWORLDS_FILE
    for path, digest in b.PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path
    paths = b.private_inputs(inputs)
    built = b.build(b.load_accepted_inputs(b.SUCCESSOR), paths)
    OUT.mkdir(parents=True, exist_ok=True)
    for batch, digest in WANT.items():
        text = b.render(built[batch][1]).encode("utf-8")
        assert hashlib.sha256(text).hexdigest() == digest, batch
        assert b.CONSTRUCTED[f"{batch}-C11-PROPOSAL.json"] == digest, batch
        target = OUT / f"{batch}-C11-PROPOSAL.json"
        if target.exists():
            assert target.read_bytes() == text, batch
        else:
            target.write_bytes(text)
        print(batch, digest, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    if args.render:
        render(args.inputs.resolve())
        return
    export(HERE.parent.parent)
    print("exported", COMMIT, flush=True)
    subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            "--render",
            "--inputs",
            str(args.inputs.resolve()),
        ],
        check=True,
        cwd=EXPORT,
    )
    print("STAGED", sorted(WANT))


if __name__ == "__main__":
    main()
