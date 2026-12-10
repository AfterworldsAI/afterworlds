# CRD Issue 15d (#231): C18 addendum, carried elapsed-time wording corrected

Claude Code wrote this on 2026-12-10, together with the C18 recording (`../recording-c18/`). This addendum supersedes the note below wherever they differ.

It does not edit the pinned files, so they keep their pins:

- `c18.json` (`0bf62b43…840e`);
- `reviewed.json`;
- `validation.json`;
- the native packet in `../native-c18/`.

It types nothing and changes no fact. The recorded file, the oracle identity and the projection do not depend on it.

## The carried wording

`c18.json` (`undecided_policy`) and `reviewed.json` carry this sentence unchanged from C17:

> Carried from C17, unchanged: Rage with no turn order (needs the Owner), the 10-minute cap against rounds (a Known Unknown), and executing rest recovery (scope).

That wording is out of date. It still presents Rage outside turn order and the 10-minute cap as open, waiting on the Owner or on a Known Unknown.

## Current position

The Codex acceptance handoff of 2026-12-10 states the position as follows. These are the handoff's words, not a quotation of the Owner: "the Owner chose GM-determined elapsed game time, same Rage across exploration and combat, with code enforcing ten minutes. No further Owner decision there." This matches the ruling already carried for C17 in `../native-c17/RAGE-NOTES-ADDENDUM.md` §3.

So, for C18:

- **Rage with no turn order** no longer needs the Owner. One Rage runs across exploration and combat. The GameMaster determines how much game time has passed.
- **The 10-minute cap** is no longer an open Known Unknown for Rage. Code compares the GameMaster-determined elapsed time with the typed cap, `effect_maximum_duration {10 minutes}` (recorded in C17), and ends the Rage at ten minutes. Code still does not convert rounds into minutes on its own.
- **Executing rest recovery** is in #231 scope (`RAGE-NOTES-ADDENDUM.md` §2). It belongs to the runtime work, not to this recording.

No further Owner decision is needed on these points.

## What stays as the candidate stated it

- **The entry restriction:** `effect_entry_restriction {refused_while_wearing: heavy}` on `rage/rage` (`classes.md`:236) is printed and needs no Owner choice.
- **Donning versus wearing:** donning Heavy armor while raging is C17's early end, `effect_ends_early` on `rage/duration`. Wearing Heavy armor refuses entry, which is C18.
- **What is worn:** whether the character sheet records the armor being worn is runtime state. The runtime integration must prove it, and until it can, it refuses entry.

Implementing elapsed time is the runtime PR's job, not this recording's. That PR cites this ruling beside `docs/architecture/known_unknowns.md`'s round-length entry and OD-15c-2, as `RAGE-NOTES-ADDENDUM.md` §3 already requires.
