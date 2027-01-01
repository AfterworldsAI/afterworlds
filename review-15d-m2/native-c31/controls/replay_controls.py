"""CRD Issue 15d (#231 M2) -- focused replay of the C31 native negative
controls only (REVIEW MATERIAL; not an acceptance, recording or publication).

    venv/Scripts/python.exe -I review-15d-m2/native-c31/controls/replay_controls.py \
        SANDBOX STORE

``SANDBOX`` is re-proved by ``sandbox.py`` exactly as the builder does. The
already built preview is reused, held to the digest the builder's report
records, never rebuilt. ``STORE`` is a G1 store holding the bound release; it
is never opened: its files are hashed, copied to a temporary directory, and
hashed again after. Runs :meth:`Env.native_controls` (the builder's own
method) on the copy and writes ``controls/c31-native-controls.json``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKET = HERE.parent
OUT = HERE / "c31-native-controls.json"
sys.dont_write_bytecode = True


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    sandbox, store = (Path(a).resolve() for a in sys.argv[1:3])
    assert "afterworlds" not in sys.modules
    spec = importlib.util.spec_from_file_location(
        "c31_builder", PACKET / "build_c31_preview.py"
    )
    assert spec and spec.loader
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    proof = b.sb.check(sandbox)
    sys.path.insert(0, str(sandbox))
    import afterworlds

    assert Path(afterworlds.__file__).resolve().is_relative_to(sandbox)
    for name, digest in b.SCRIPT_PINS.items():
        assert b.sha((b.SCRIPTS / name).read_bytes()) == digest, name
    sys.path.insert(0, str(b.SCRIPTS))
    import common as c
    from excise import excise

    from afterworlds.ingestion.mechanical.bound_corpus import load_bound_corpus
    from afterworlds.persistence.database import create_engine, create_session_factory
    from afterworlds.persistence.orm.base import Base

    E = b.Env(c, excise)
    built = json.loads(b.REPORT.read_text("utf-8"))
    raw = b.PREVIEW.read_bytes()
    assert b.sha(raw) == built["preview"]["sha256"], "preview moved"
    preview = E.load(b.PREVIEW)
    assert E.serialize(preview) == raw
    ident = E.identify(E.candidate_from(preview))
    assert str(ident.projection_uuid) == built["summary"]["projection"]

    originals = [p for p in (store, Path(f"{store}-wal")) if p.exists()]
    before = {p.name: sha(p) for p in originals}
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "afterworlds.db"
        for p in originals:
            shutil.copyfile(p, Path(tmp) / p.name.replace(store.name, db.name))
        engine = create_engine(f"sqlite:///{db}")
        try:
            Base.metadata.create_all(engine)
            with create_session_factory(engine)() as s:
                bnd = preview.oracle.binding
                corpus = load_bound_corpus(s, bnd.package_uuid, bnd.release_version)
                controls = E.native_controls(s, corpus, preview)
        finally:
            engine.dispose()
    after = {p.name: sha(p) for p in originals}
    assert after == before, "store changed"

    report = {
        "review_only": "not an acceptance, recording, publication or activation",
        "sandbox": {k: v for k, v in proof.items() if k != "sandbox"},
        "builder_sha256": sha(PACKET / "build_c31_preview.py"),
        "preview_sha256": b.sha(raw),
        "preview_projection": str(ident.projection_uuid),
        "store_copied_from": {"name": store.name, "sha256": before},
        "store_unchanged": True,
        "unmodified_candidate_findings": [],
        "controls": controls,
    }
    OUT.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", "utf-8")
    print(
        json.dumps(
            {k: v["as_expected"] for k, v in controls.items()}, indent=1, sort_keys=True
        )
    )


if __name__ == "__main__":
    main()
