"""Merge a path-limited detect-secrets scan into the committed baseline.

``detect-secrets scan --baseline .secrets.baseline FILES`` rewrites the
baseline to only FILES; a full rescan churns unrelated entries. This keeps the
HEAD baseline and replaces only the entries of the files changed in HEAD with
the fresh scan's (dropping a file's entries if the scan found none), in the
baseline's own key order and formatting. Run from the repository root after
the path-limited scan:

    python review-15d-m1/recording-c16/merge_secrets_baseline.py
"""

from __future__ import annotations

import json
import subprocess


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def main() -> None:
    old = json.loads(git("show", "HEAD:.secrets.baseline"))
    with open(".secrets.baseline", encoding="utf-8") as f:
        scan = json.load(f)
    files = git("diff", "--name-only", "HEAD~1", "HEAD").decode().split()
    keys = {f.replace("/", "\\") for f in files}
    results = dict(old["results"])
    for key in keys:
        results.pop(key, None)
        if key in scan["results"]:
            results[key] = scan["results"][key]
    dropped = sorted(
        k for k in keys if k in old["results"] and k not in scan["results"]
    )
    old["results"] = dict(sorted(results.items()))
    with open(".secrets.baseline", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(old, indent=2) + "\n")
    print("scanned", len(keys), "in scan", len(scan["results"]), "dropped", dropped)


if __name__ == "__main__":
    main()
