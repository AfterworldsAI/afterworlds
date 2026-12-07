# Owner Decision, 7 December 2026 — later-level Hit Point gain floor

**Decision.** The minimum of 1, applied after the Constitution modifier, governs
**both** later-level Hit Point gains: the rolled gain and the fixed value taken
instead of rolling.

**Source line** (`character-creation.md:775`): "Roll that die, add your
Constitution modifier to the roll (minimum of 1) … Instead of rolling, you can
use the fixed value shown in the Fixed Hit Points by Class table."

**Effect on the candidate.** None on its bytes. Raw candidate C13 already types
the rule as one `level_hit_point_gain` fact with `minimum_total: 1` and
`or_fixed_value: true`, which reads the floor onto either method. The decision
settles the reading recorded as open in `../candidate-c13/DECISION-EVIDENCE.md`;
`c13.json` stays pinned at `d0b0bb4c…0221`.

**Where it is carried.**

* `LevelHitPointGainFact` docstring and the `5d-lift-schema-24-to-25` rationale
  (commit `34cd6af2`).
* `build_c13_preview.py`: `floor.rolled_1_with_modifier_-5_adds` and
  `floor.fixed_4_with_modifier_-5_adds` are both 1, computed from the preview's
  bytes; and the delivered `sheet_legality` check, unchanged, judges a level 2
  Wizard with Constitution 3 legal at maximum 3 and `inconsistent` at 2 for both
  the rolled-1 and the fixed gain.

The level 1 amount has no stated minimum and none is applied to it.

This record grants no acceptance, recording, publication or activation.
