"""orjson PYSEC-2026-4403/-4404/-4405/-4406: the evidence for CI's ignore.

The suite-wide guard in ``tests/conftest.py`` fails any test that drives a
call to the affected ``orjson.loads``/``orjson.dumps``. This module proves
the guard binds, including on other threads and through a library. Every
installed orjson consumer is a reviewed one and goes through the module
attributes the guard replaces. Afterworlds code reaches none of them. Real
embedded Chroma I/O makes no affected call. All inputs are benign.
"""

from __future__ import annotations

import importlib.metadata
import re
import threading
import warnings
from pathlib import Path

import orjson
from chromadb.api.shared_system_client import SharedSystemClient
from fastapi.responses import ORJSONResponse

from afterworlds.pipeline.retrieval.client import build_isolated_test_chroma_client
from afterworlds.pipeline.retrieval.embedding import DeterministicFakeEmbeddingFunction
from tests.conftest import take_orjson_calls

# Every installed module that imports orjson, as reviewed for these advisories.
# None is on a supported runtime path: chromadb's HTTP client and server
# (Afterworlds builds only embedded clients, pipeline/retrieval/client.py),
# FastAPI's opt-in ORJSONResponse (never used in src/), and mypy's cache
# (dev tooling only, never imported at runtime). A new or changed consumer
# fails here and needs review before the ignore can stand.
REVIEWED_CONSUMERS = {
    "chromadb/api/async_fastapi.py",
    "chromadb/api/base_http_client.py",
    "chromadb/api/fastapi.py",
    "chromadb/server/fastapi/__init__.py",
    "fastapi/responses.py",
    "mypy/util.py",
}
# The guard replaces module attributes, so only attribute access is visible to it.
_IMPORTS_ORJSON = re.compile(
    rb"^\s*(?:import\s+orjson\b|from\s+orjson\b)|import_module\(\s*[\"']orjson",
    re.MULTILINE,
)
_BINDS_A_NAME = re.compile(rb"^\s*from\s+orjson(?:\.orjson)?\s+import\b", re.MULTILINE)


def test_the_guard_records_direct_threaded_and_library_calls() -> None:
    worker = threading.Thread(target=orjson.dumps, args=(["a", 1],))
    worker.start()
    worker.join()
    from orjson import loads  # bound after the guard: the guarded function

    assert loads(b'{"a": 1}') == {"a": 1}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # FastAPI deprecates the class itself
        ORJSONResponse(content=[["a"], 1])

    calls = take_orjson_calls()
    assert [c.split(" ", 1)[0] for c in calls] == [
        "orjson.dumps",
        "orjson.loads",
        "orjson.dumps",
    ]
    assert "fastapi" in calls[2] and "responses.py" in calls[2]


def test_installed_orjson_consumers_are_the_reviewed_set() -> None:
    found: set[str] = set()
    binds_a_name: set[str] = set()
    for dist in importlib.metadata.distributions():
        if dist.metadata["Name"].lower() == "orjson":
            continue
        for file in dist.files or ():
            # Packages' own test suites are never imported at runtime.
            if file.suffix != ".py" or {"test", "tests"} & set(file.parts):
                continue
            source = Path(str(dist.locate_file(file))).read_bytes()
            if b"orjson" not in source or not _IMPORTS_ORJSON.search(source):
                continue
            found.add(file.as_posix())
            if _BINDS_A_NAME.search(source):
                binds_a_name.add(file.as_posix())

    assert found == REVIEWED_CONSUMERS
    assert not binds_a_name


def test_afterworlds_reaches_no_reviewed_consumer() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "afterworlds"
    uses = re.compile(
        r"\borjson\b|ORJSONResponse|chromadb\.server|chroma_api_impl"
        r"|\b(?:Async)?HttpClient\s*\(|\bCloudClient\b"
    )
    offenders = [
        f"{path.relative_to(src)}:{n}"
        for path in src.rglob("*.py")
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if uses.search(line)
    ]
    assert offenders == []


def test_embedded_chroma_io_makes_no_affected_call(tmp_path: Path) -> None:
    ef = DeterministicFakeEmbeddingFunction()
    path = str(tmp_path / "chroma")
    client = build_isolated_test_chroma_client(path)
    collection = client.get_or_create_collection(
        "orjson_probe", embedding_function=ef, metadata={"purpose": "probe"}
    )
    ids = ["a", "b", "c"]
    documents = ["first turn prose", "second turn prose", "third turn prose"]
    collection.add(
        ids=ids,
        documents=documents,
        embeddings=ef(documents),
        metadatas=[{"story_id": "s1", "turn": i, "w": 0.5} for i in range(3)],
    )
    collection.upsert(ids=["d"], documents=["fourth"], metadatas=[{"story_id": "s2"}])
    collection.update(ids=["a"], metadatas=[{"story_id": "s1", "turn": 9}])
    assert collection.count() == 4
    assert collection.get(where={"story_id": "s1"})["ids"] == ids
    hits = collection.query(query_texts=["second turn prose"], n_results=2)
    assert hits["ids"][0][0] == "b"
    assert len(collection.peek(limit=2)["ids"]) == 2
    collection.delete(where={"story_id": "s2"})
    collection.modify(metadata={"purpose": "probe", "round": 2})
    assert [c.name for c in client.list_collections()] == ["orjson_probe"]

    # Reopen from disk: what was written persisted and reads back.
    SharedSystemClient.clear_system_cache()
    reopened = build_isolated_test_chroma_client(path)
    stored = reopened.get_collection("orjson_probe", embedding_function=ef)
    assert sorted(stored.get(include=["metadatas"])["ids"]) == ids
    reopened.delete_collection("orjson_probe")
    SharedSystemClient.clear_system_cache()

    assert take_orjson_calls() == []
