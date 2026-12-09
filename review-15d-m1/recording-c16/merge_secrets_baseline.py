"""Merge a path-limited detect-secrets scan into the committed baseline.

``detect-secrets scan --baseline .secrets.baseline FILES`` rewrites the
baseline to only FILES; a full rescan churns unrelated entries. This keeps the
HEAD baseline and replaces only the entries of FILES (the same paths the scan
was given) with the fresh scan's (dropping a file's entries if the scan found
none), in the baseline's own key order and formatting. Run from the
repository root after the path-limited scan:

    python review-15d-m1/recording-c16/merge_secrets_baseline.py FILES...
"""

from __future__ import annotations

import json
import subprocess
import sys


def main() -> None:
    old = json.loads(
        subprocess.run(
            ["git", "show", "HEAD:.secrets.baseline"], capture_output=True, check=True
        ).stdout
    )
    with open(".secrets.baseline", encoding="utf-8") as f:
        scan = json.load(f)
    keys = {f.replace("/", "\\") for f in sys.argv[1:]}
    assert keys, "name the files the scan was given"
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
