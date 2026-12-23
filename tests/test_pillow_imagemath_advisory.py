"""Pillow GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940: evidence that it is unreachable.

The advisory is ImageMath's integer divide and modulo (``div_I``/``mod_I``)
overflowing on ``INT32_MIN`` and ``-1``. Every Pillow release through 13.0.0 is
affected. Pillow is installed only because pdfplumber requires it; pdfplumber
imports it only for page rendering (``pdfplumber.display``), which Afterworlds
never uses. The suite-wide guard in ``tests/conftest.py`` fails any test that
drives an affected operation. This module proves the guard binds, that every
installed ImageMath consumer is a reviewed one, and that Afterworlds code
reaches none of them. All inputs are benign.
"""

from __future__ import annotations

import ast
import importlib.metadata
import re
from collections.abc import Iterator
from pathlib import Path

from packaging.version import Version
from PIL import Image, ImageMath

from tests.conftest import take_imagemath_calls

ROOT = Path(__file__).resolve().parents[1]

# Every installed module that uses ImageMath, as reviewed for this advisory.
# ImageMath.py is the module itself. Before 13.0, Pillow's own GIF writer used
# it for a transparency mask with max, multiply and convert only, never
# divide or modulo; 13.0 dropped that use. A new or changed consumer fails
# here and needs review.
REVIEWED_CONSUMERS = {"PIL/ImageMath.py"} | (
    {"PIL/GifImagePlugin.py"}
    if Version(importlib.metadata.version("pillow")) < Version("13")
    else set()
)
_IMAGEMATH_NAMES = {"ImageMath", "_imagingmath"}
# Cheap byte prefilter; the AST check below ignores comments and strings.
_MENTIONS_IMAGEMATH = re.compile(rb"\b(?:ImageMath|_imagingmath)\b")


def _names(tree: ast.AST) -> Iterator[str]:
    """Every module, imported, attribute and variable name the code uses."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            if isinstance(node, ast.ImportFrom) and node.module:
                yield from node.module.split(".")
            for alias in node.names:
                yield from alias.name.split(".")
        elif isinstance(node, ast.Attribute):
            yield node.attr
        elif isinstance(node, ast.Name):
            yield node.id


def _binds_binop(tree: ast.AST) -> bool:
    # The guard replaces the module attribute, so a bound name would bypass it.
    return any(
        isinstance(node, ast.ImportFrom)
        and (node.module or "").split(".")[-1] == "_imagingmath"
        for node in ast.walk(tree)
    )


def _benign(op: str) -> int:
    a = Image.new("I", (1, 1), 7)
    b = Image.new("I", (1, 1), 2)
    ops = {
        "/": lambda args: args["a"] / args["b"],
        "%": lambda args: args["a"] % args["b"],
        "+": lambda args: args["a"] + args["b"],
    }
    out = ImageMath.lambda_eval(ops[op], a=a, b=b)
    return int(out.getpixel((0, 0)))


def test_the_guard_records_integer_divide_and_modulo_only() -> None:
    assert (_benign("/"), _benign("%"), _benign("+")) == (3, 1, 9)

    calls = take_imagemath_calls()
    assert [c.split(" called", 1)[0] for c in calls] == [
        "ImageMath div_I",
        "ImageMath mod_I",
    ]
    assert all("test_pillow_imagemath_advisory.py" in c for c in calls)


def test_installed_imagemath_consumers_are_the_reviewed_set() -> None:
    found: set[str] = set()
    binds_binop: set[str] = set()
    for dist in importlib.metadata.distributions():
        for file in dist.files or ():
            # Packages' own test suites are never imported at runtime.
            if file.suffix != ".py" or {"test", "tests"} & set(file.parts):
                continue
            source = Path(str(dist.locate_file(file))).read_bytes()
            if not _MENTIONS_IMAGEMATH.search(source):
                continue
            tree = ast.parse(source)
            if _IMAGEMATH_NAMES.isdisjoint(_names(tree)):
                continue
            found.add(file.as_posix())
            if _binds_binop(tree):
                binds_binop.add(file.as_posix())

    assert found == REVIEWED_CONSUMERS
    assert not binds_binop


def test_afterworlds_reaches_no_pillow_surface() -> None:
    # Rendering is the only pdfplumber/pdfminer path that loads Pillow.
    surface = {
        "PIL",
        "ImageMath",
        "_imagingmath",
        "to_image",
        "ImageWriter",
        "pypdfium2",
    }
    offenders: list[str] = []
    importers: set[str] = set()
    for top in ("src", "scripts"):
        for path in (ROOT / top).rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            tree = ast.parse(path.read_bytes())
            used = set(_names(tree))
            if hits := surface & used:
                offenders.append(f"{rel}: {sorted(hits)}")
            for node in ast.walk(tree):
                if isinstance(node, ast.Import | ast.ImportFrom):
                    modules = (
                        [node.module or ""]
                        if isinstance(node, ast.ImportFrom)
                        else [a.name for a in node.names]
                    )
                    if any(m.split(".")[0] == "pdfplumber" for m in modules):
                        importers.add(rel)
                    if any(m.startswith("pdfplumber.display") for m in modules):
                        offenders.append(f"{rel}: pdfplumber.display")

    assert offenders == []
    # The one reader: text and rects only, from the SHA-256-bound SRD PDF.
    assert importers == {"src/afterworlds/ingestion/corpus/pdf_source.py"}
