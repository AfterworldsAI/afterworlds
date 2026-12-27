"""What a refused Turn may tell the party — CRD Issue 15d (#231 M1, AC6).

A shown Turn's refusal reaches the player as the Turn's
``pipeline_error_summary``. Its precise text is written for the GameMaster
and the log, and can name what the party must not learn:

* a creature's trait and whether its Reaction or a use remains (Split,
  Parry, another creature's Reaction or trait), and with Split the Hit Point
  band its hold implies;
* a creature's template record key (``monsters.…``/``animals.…``), which
  names its true stat block, its uses and its traits;
* an id (uuid) or token of a creature the party's view of the map leaves
  out, or of no token at all. A record's id (a rest, a Rage attestation, a
  projection) names no creature and stays as written.

:func:`public` is applied once at the player boundary (the orchestrator),
after the seams, so every seam, certificate and AC1 comparison still reads
the precise refusal. A protected refusal becomes :data:`GENERIC` with its
kind; the precise text is logged. Otherwise each uuid becomes the name the
party sees (``your character``, or a seen token's label or id).

The party's view is the established projection, :class:`.aura_reach.Placement`
(the landed truth and the Turn's ``player_snapshot``). Without one, no
creature is known to be seen. Text redaction cannot hide that a refusal
happened at all: a hold that fires only while a Reaction remains still
differs from silence (surfaced, #231 M1 residue).
"""

from __future__ import annotations

import logging
import re
from uuid import UUID

from afterworlds.pipeline.rpg.aura_reach import Placement
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

__all__ = ["GENERIC", "protected", "public", "public_error"]

logger = logging.getLogger(__name__)

#: The player's refusal for a protected detail: the established "can't be
#: resolved here yet" (:mod:`.aura_reach`) and a next step that encodes nothing.
GENERIC = "this action can't be resolved here yet; choose another action"

_UUID = re.compile(
    r"(?:\b(creature|character)[ :])?\b([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\b",
    re.IGNORECASE,
)
#: A uuid that names a record, not a creature, which the party may read: a
#: quoted attestation (``'…' is not the character's standing Rage``) or one
#: after its record's noun (``rest …``, ``projection …``). A creature's id is
#: printed bare or after its kind, never so.
_RECORD = re.compile(
    r"(?:\b(?:rest|Rage|sequence|pending roll|decision|projection) |')$"
)
#: Another creature's trait or state, by the phrasing the seams use for it.
#: A creature's trait is Title Case ("the target's Split", "Parry"); a
#: character's own feature is a lower-case record key ("the target's
#: classes.…"), which the player may read.
_PROTECTED = re.compile(
    r"\b(?:monsters|animals)\.[a-z0-9_]"
    r"|\bthe target's [A-Z]"
    r"|\banother (?:creature|combatant)(?:'s|\s+stands)\b"
    r"|\ba covering (?:creature|combatant)'s"
    r"|\ba creature's Reaction\b"
    r"|\ba creature whose Reaction\b"  # burst: reaction_coverage, auras_in_range
    r"|\bReactive(?: Heads)? may give it\b"  # reactions: a reactor's Reactive
    r"|\buse\(s\) left\b"  # service._limited_uses: a creature's Recharge, X/Day
)


def protected(text: str) -> bool:
    """Whether *text* names another creature's trait, state or stat block."""
    return _PROTECTED.search(text) is not None


def _seen(placement: Placement | None, word: str) -> str | None:
    """The party's name for the token of *word* (a subject id or token id)
    when the party's view shows it, else ``None``."""
    if placement is None:
        return None
    for token in placement.snapshot.tokens:
        if word in (token.token_id, token.ref.partition(":")[2]):
            shown = placement.party.token(token.token_id)
            return None if shown is None else shown.label or shown.token_id
    return None


def public(text: str, placement: Placement | None, own: UUID | None) -> str | None:
    """*text* as the party may read it, or ``None`` where it must become
    :data:`GENERIC` (see the module docstring). *own*: the acting sheet."""
    if protected(text):
        return None
    if placement is not None:
        for token in placement.snapshot.tokens:
            hidden = placement.party.token(token.token_id) is None
            if hidden and re.search(rf"\b{re.escape(token.token_id)}\b", text):
                return None
    names: dict[str, str] = {}
    for match in _UUID.finditer(text):
        uid = match.group(2).lower()
        if own is not None and uid == str(own):
            names[uid] = "your character"
            continue
        name = _seen(placement, uid)
        record = match.group(1) is None and _RECORD.search(text, 0, match.start())
        if name is None and record:
            names.setdefault(uid, match.group(0))
            continue
        if name is None:
            return None
        names[uid] = name
    return _UUID.sub(lambda m: names[m.group(2).lower()], text)


def public_error(exc: Exception, placement: Placement | None, own: UUID | None) -> str:
    """The player's text for *exc*, a refused Turn's error: an
    :class:`AdjudicationRefusal` keeps its kind. A changed text is logged
    precisely, so the diagnosis survives the redaction."""
    if isinstance(exc, AdjudicationRefusal):
        kind, detail = f"[{exc.kind.value}] ", exc.detail
    else:
        kind, detail = "", str(exc)
    shown = public(detail, placement, own)
    told = f"{kind}{GENERIC if shown is None else shown}"
    cause = exc.__cause__
    if told != f"{kind}{detail}" or isinstance(cause, AdjudicationRefusal):
        # A seam may already keep the precise detail only on the cause.
        logger.warning(
            "a refusal was reworded for the party: %s (cause: %s)", exc, cause
        )
    return told
