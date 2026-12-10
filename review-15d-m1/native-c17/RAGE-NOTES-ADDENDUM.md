# CRD Issue 15d (#231): C17 addendum, Rage notes corrected and rulings carried

Written by Claude Code on 2026-12-10, with the C17 recording (`../recording-c17/`). It corrects one note in the pinned raw candidate and carries two instructions from the Codex handoff of 2026-12-10. The pinned files (`../candidate-c17/c17.json` `0802ad76…3bfd`, `../candidate-c17/reviewed.json`, the builder and the reports) are not edited, so they keep their pins. This addendum supersedes the notes below wherever they differ. It types nothing and changes no fact, so the recorded file, the oracle identity and the projection do not depend on it.

## 1. Spellcasting: correction

`c17.json` and `reviewed.json`, in the prose-kept entry for `classes.md`:248, say:

> No Concentration or Spells. Not typed. A Barbarian has no spellcasting in the SRD; a runtime reader must refuse to enter Rage while the character is concentrating

"A Barbarian has no spellcasting in the SRD" is wrong for a multiclassed character. A Barbarian who also has levels in a spellcasting class casts that class's spells normally when not raging. The source restricts only a raging character (`classes.md`:248, "_No Concentration or Spells._ You can't maintain Concentration, and you can't cast spells."). So:

- While Rage is active, the character can't cast spells and can't maintain Concentration.
- While Rage is not active, a multiclassed Barbarian's spellcasting is not restricted by Rage.
- The component stays prose and untyped. A runtime reader must refuse to cast while raging and refuse to keep Concentration while raging. It must not refuse casting by a character who is not raging.

The refusal to enter Rage while concentrating stays as the candidate stated it.

## 2. Rest recovery: in #231 scope

The candidate README's "Genuinely open" item 3 held executing rest recovery as outside scope until the Owner authorized a rest operation. The Codex handoff of 2026-12-10 states: "Rest recovery is in #231 scope." The typed amounts (one expended use on a Short Rest, all expended uses on a Long Rest) are recorded in C17. Executing them belongs to #231's runtime work, not to this recording. Nothing here adds a rest operation.

## 3. Elapsed time: Owner ruling, as relayed

The Codex handoff of 2026-12-10 relays a new Owner ruling: "GM supplies elapsed time across exploration and combat; code enforces ten minutes." These are the handoff's words, not a quotation of the Owner.

What it settles for the C17 notes:

- **The 10-minute cap** (candidate README, "Genuinely open" item 2). The GameMaster supplies how much time has passed, in exploration and in combat. Code compares that elapsed time with the typed cap (`effect_maximum_duration {10 minutes}`) and ends the Rage at 10 minutes. Code still does not convert rounds into minutes on its own.
- **Rage with no turn order** (item 1). Elapsed time is GameMaster-supplied outside combat too. How the turn-edge duration and the extension window are counted outside a tracked encounter is for the runtime work to implement under this ruling. This recording decides nothing further.

Reconcile in the runtime PR: `docs/architecture/known_unknowns.md`:541 ("A round and a turn have no length this layer may read") and OD-15c-2's "without a general healing/rest-resource engine or story clock". The ruling has the GameMaster supply the time, so neither text is contradicted. That PR should cite this ruling beside them.
