"""Say whether a pull request changes only documentation, so CI can skip the suite.

usage: ci_changes.py BASE HEAD

Prints ``docs_only=true`` or ``docs_only=false`` for ``$GITHUB_OUTPUT``, and
the reason on standard error. A change is docs-only when every file it touches
is a Markdown file in one of ``DOCS_DIRS`` (or at the repository root) that
nothing which builds or tests the project reads. A file counts as read when its
path, its name in quotes, or a folder it sits in below its docs folder appears
in any file under ``READERS``. Prompt contracts and source snapshots under
``docs/`` are read at run time and by tests, so they are never docs-only.

Every doubt runs the full suite: an empty or unreadable diff, any other kind of
file, and any file the readers mention. This only ever skips work; it never
changes what the full suite checks when it runs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import PurePosixPath

#: Folders whose Markdown files may skip the suite. ``docs/prompts`` and
#: ``docs/sources`` are deliberately absent: the code and the tests read them.
DOCS_DIRS: tuple[str, ...] = ("docs/decisions", "docs/architecture", "docs/legacy")

#: Where a file that builds or tests the project could name a document it reads.
READERS: tuple[str, ...] = (
    "src",
    "tests",
    "scripts",
    "frontend",
    "pyproject.toml",
    "MANIFEST.in",
    ".github",
)


def changed_files(base: str, head: str) -> list[str]:
    """The files the change adds, edits, deletes or renames (both names)."""
    out = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", f"{base}", f"{head}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def mentioned(needle: str) -> bool:
    """Whether any reader file contains *needle* as plain text."""
    found = subprocess.run(
        ["git", "grep", "-q", "-F", "-e", needle, "--", *READERS],
        capture_output=True,
        text=True,
    )
    if found.returncode > 1:
        raise RuntimeError(found.stderr.strip() or "git grep failed")
    return found.returncode == 0


def _home(path: PurePosixPath) -> str | None:
    """The docs folder *path* belongs to, ``""`` for the root, else None."""
    if len(path.parts) == 1:
        return ""
    text = str(path)
    for folder in DOCS_DIRS:
        if text.startswith(folder + "/"):
            return folder
    return None


def why_not_docs_only(path: str) -> str | None:
    """None when *path* may skip the suite, else the reason it may not."""
    p = PurePosixPath(path)
    if p.suffix.lower() != ".md":
        return f"{path} is not a Markdown file"
    home = _home(p)
    if home is None:
        return f"{path} is outside the documentation folders"
    needles = [path, f'"{p.name}"', f"'{p.name}'"]
    # Folders between the docs folder and the file: a reader may open the
    # whole folder ("docs/architecture/issue-15d-srd-inventory").
    folder = p.parent
    while str(folder) not in (home, "."):
        needles += [str(folder), f'"{folder.name}"', f"'{folder.name}'"]
        folder = folder.parent
    for needle in needles:
        if mentioned(needle):
            return f"{path} is read by the code or the tests ({needle})"
    return None


def decide(base: str, head: str) -> tuple[bool, str]:
    """Whether the change from *base* to *head* is docs-only, and why."""
    try:
        files = changed_files(base, head)
        if not files:
            return False, "no changed files found"
        for path in files:
            reason = why_not_docs_only(path)
            if reason is not None:
                return False, reason
    except (OSError, RuntimeError, subprocess.CalledProcessError) as err:
        return False, f"could not read the change: {err}"
    return True, f"{len(files)} documentation file(s) only"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    docs_only, reason = decide(argv[1], argv[2])
    print(f"docs_only={'true' if docs_only else 'false'}")
    print(f"{'Docs-only' if docs_only else 'Full suite'}: {reason}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
