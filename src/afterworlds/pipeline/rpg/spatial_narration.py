"""Recording places from ordinary narration (issue #211 M3, acceptance 16).

After the Extractor reports what the narration established about places
(``models/spatial_narration.py``), this records it on the story's spatial
records, in the Turn's delivery-gated transaction:

- an ``enter`` report makes that place the story's active scene, starting a
  record for a place seen for the first time and reopening the record of a
  place the party comes back to, as it was left, with anything the story
  established there while they were away;
- every other report goes to the record of the place it names, or of where
  the party is, as typed updates staged as one new revision;
- a report the map can't take is dropped with its reason, and the Turn goes
  on. No model call, no rules: the mapper only records.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from afterworlds.mapper import store
from afterworlds.mapper.models import Revision, blank_snapshot
from afterworlds.mapper.narration import PartyMember, place_seed, slug, translate
from afterworlds.mapper.views import player_snapshot, text_view
from afterworlds.models.spatial_narration import (
    CreatureReport,
    EnterPlace,
    HeightReport,
    PlannedHeights,
    SpatialReport,
    StopReport,
)

#: The story's character as a party token, or ``None`` when it has none.
PartyReader = Callable[[UUID], PartyMember | None]


@dataclass
class NarrationRecord:
    """What a Turn's reports did: the revisions staged, the place the party
    is now in, and the reports dropped with their reasons."""

    staged: list[Revision] = field(default_factory=list)
    active_place: str | None = None
    refused: list[str] = field(default_factory=list)
    #: Where the prose stopped a drawn move (Branching Mode): not facts
    #: about a place, so the caller settles them against the move.
    stops: list[StopReport] = field(default_factory=list)
    #: How high the prose left the Sojourner whose drawn move is still to be
    #: settled, handed back for the same reason.
    rises: list[HeightReport] = field(default_factory=list)
    #: Reports the map couldn't take of the place the party is in while the
    #: drawn move is unsettled: told again after it.
    again: list[SpatialReport] = field(default_factory=list)


class NarrationRecorder:
    def __init__(
        self,
        party_reader: PartyReader,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._party_reader = party_reader
        self._clock = clock or (lambda: datetime.now(UTC))

    @staticmethod
    def scene_text(
        session: Session, story_id: UUID, path: store.Path = None
    ) -> str | None:
        """The player-visible scene the story is in (on *path*, the branch's
        own), as the per-Turn consult gives it to every pass, or ``None``
        before the story has a place. A plain read: no model call, nothing
        staged."""
        scene = store.active_scene(session, story_id, path)
        if scene is None:
            return None
        record, revision = scene
        return text_view(player_snapshot(revision.snapshot), label=record.label)

    def record(
        self,
        session: Session,
        story_id: UUID,
        reports: Sequence[SpatialReport],
        *,
        turn_id: UUID | None,
        node_id: UUID | None = None,
        hold_place: bool = False,
        path: store.Path = None,
        branching: bool = False,
        planned: Sequence[PlannedHeights] = (),
        moving: bool = False,
    ) -> NarrationRecord:
        """Stage *reports* in *session*. With *hold_place* (play waits on a
        roll or reaction) the party can't go to another place: such an
        ``enter`` is dropped. With a *path*, everything is read and staged on
        that branch of the story. A *branching* story notes the place entered
        at *node_id*, so each branch keeps its own scene. The Planner's
        *planned* heights fill in what the story leaves out of the place the
        party ends the Turn in (issue #211, flight). While a drawn move is
        *moving* the Sojourner, the heights the prose gives them are handed
        back too, for after it settles, with what of the place the map couldn't
        take before then. ``stop`` reports
        are handed back in :attr:`NarrationRecord.stops`. Raises only for a
        store failure."""
        out = NarrationRecord()
        out.stops = [r for r in reports if isinstance(r, StopReport)]
        reports = [r for r in reports if not isinstance(r, StopReport)]
        if moving:
            member = self._party_reader(story_id)
            name = slug(member.label) if member is not None else ""
            into = [slug(r.place) for r in reports if isinstance(r, EnterPlace)]

            def here_now(r: SpatialReport) -> bool:
                """Whether *r* is about the place the Turn ends in: how high
                they were in the one they left says nothing of it."""
                if not into or hold_place or not r.place:
                    return True
                return slug(r.place) == into[-1]

            ours = [
                r
                for r in reports
                if isinstance(r, HeightReport) and slug(r.who) == name
            ]
            reports = [r for r in reports if r not in ours]
            out.rises = [r for r in ours if here_now(r)]
            seen: list[HeightReport] = []
            for i, r in enumerate(reports):
                # A creature report can give the Sojourner's height as well;
                # a height report has the last word, as on the map.
                if (
                    isinstance(r, CreatureReport)
                    and slug(r.name) == name
                    and r.height_ft is not None
                ):
                    if here_now(r):
                        seen.append(HeightReport(who=r.name, height_ft=r.height_ft))
                    reports[i] = r.model_copy(update={"height_ft": None})
            out.rises = [*seen, *out.rises]
        if not reports and not planned:
            return out
        active = store.active_scene(session, story_id, path)
        here: str | None = active[0].place_key if active is not None else None
        labels: dict[str, str] = {}
        if active is not None:
            labels[active[0].place_key] = active[0].label
        groups: dict[str, list[SpatialReport]] = {}
        entered: str | None = None
        # Where the party ends the Turn first, whatever order the reports
        # came in: a report with no place is about that place.
        for report in reports:
            if not isinstance(report, EnterPlace):
                continue
            if hold_place and slug(report.place) != here:
                out.refused.append(
                    f"{report.place}: play waits on a roll, so the party"
                    " stays where it is"
                )
                continue
            here = slug(report.place)
            entered = here
            labels.setdefault(here, report.place)
            groups.setdefault(here, []).append(report)
        for report in reports:
            if isinstance(report, EnterPlace):
                continue
            key = slug(report.place) if report.place else here
            if key is None:
                out.refused.append(
                    f"{_name(report)}: the story hasn't placed the party anywhere yet"
                )
                continue
            labels.setdefault(key, report.place or key)
            groups.setdefault(key, []).append(report)

        if planned and here is not None:
            groups.setdefault(here, [])

        party = self._party_reader(story_id) if entered is not None else None
        now = self._clock()
        for key, batch in groups.items():
            record = store.place_record(
                session, story_id=story_id, place_key=key, path=path
            )
            if record is None:
                store.begin_scene(
                    session,
                    story_id=story_id,
                    place_key=key,
                    label=labels[key],
                    snapshot=blank_snapshot(1, 1),
                    seed=place_seed(str(story_id), key),
                    now=now,
                    turn_id=turn_id,
                    activate=key == entered,
                )
                record = store.place_record(
                    session, story_id=story_id, place_key=key, path=path
                )
                assert record is not None  # noqa: S101 — just begun
            map_record, revision = record
            translation = translate(
                revision.snapshot,
                batch,
                revision=revision.revision,
                seed=map_record.seed,
                party=party if key == entered else None,
                planned=planned if key == here else (),
                judged=branching,
            )
            out.refused.extend(translation.refused)
            if moving and key == here:
                out.again = translation.again
            if translation.updates:
                out.staged.append(
                    store.stage_revision(
                        session,
                        map_id=map_record.map_id,
                        updates=translation.updates,
                        base_revision=revision.revision,
                        now=now,
                        turn_id=turn_id,
                        node_id=node_id,
                        path=path,
                    )
                )
        if entered is not None:
            resumed = store.resume_scene(session, story_id=story_id, place_key=entered)
            if branching and resumed is not None:
                store.enter_scene(
                    session,
                    story_id=story_id,
                    map_id=resumed.map_id,
                    now=now,
                    node_id=node_id,
                    turn_id=turn_id,
                )
        out.active_place = entered if entered is not None else here
        return out


def _name(report: SpatialReport) -> str:
    for attr in ("name", "thing", "place"):
        value = getattr(report, attr, "")
        if value:
            return str(value)
    return report.kind


__all__ = ["NarrationRecord", "NarrationRecorder", "PartyReader"]
