"""#231 M1: the production orchestrator reaches the story reader for Bound
and Confer Fire Resistance holders (``pipeline_wiring``). Unwired, the
service's damage and fall checks see no story creature and pass silently
(their ``shortcut:``), with every injected-reader test green."""

from __future__ import annotations

from uuid import uuid4

import afterworlds.persistence.orm.dnd5e_state  # noqa: F401
from afterworlds.persistence.database import create_engine, create_session_factory
from afterworlds.persistence.orm.base import Base
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService


def test_build_orchestrator_wires_the_template_reader_and_the_fall_check(
    tmp_path,  # type: ignore[no-untyped-def]
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    import afterworlds.api.pipeline_wiring as wiring_module
    from afterworlds.pipeline.orchestrator.service import OrchestratorService

    monkeypatch.setenv(
        "AFTERWORLDS_RETRIEVAL_PERSIST_DIRECTORY", str(tmp_path / "chroma_data")
    )
    captured: dict[str, object] = {}

    class _Capturing:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(wiring_module, "OrchestratorService", _Capturing)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        wiring_module.build_orchestrator(create_session_factory(engine))
        service = captured["rpg_adjudication_service"]
        assert isinstance(service, RpgAdjudicationPassService)
        assert service._template_loader is not None  # noqa: SLF001
        # The real reader runs its query: an empty story holds no holder.
        assert service._shared_holders(uuid4()) == []  # noqa: SLF001
        # The orchestrator's pre-die fall hook finds the service's check.
        orch = object.__new__(OrchestratorService)
        orch._rpg_adjudication_service = service  # noqa: SLF001
        check = orch._fall_shared(uuid4())  # noqa: SLF001
        assert check is not None
        check(((0, 0),), ())
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
