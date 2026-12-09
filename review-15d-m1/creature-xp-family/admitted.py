"""Print the admitted creature-reward templates: every C16 profile with an XP
fact minus the family test's HELD map, one per line (the body of
``creature_rewards.REVIEWED_TEMPLATES``).

Usage, from the repository root:
    python review-15d-m1/creature-xp-family/admitted.py [site-packages ...]
The optional paths are added after ``src`` and ``.`` (for a worktree whose
own environment is elsewhere).
"""

import sys

sys.path[:0] = ["src", ".", *sys.argv[1:]]

from tests.pipeline.rpg.test_creature_reward_family import (  # noqa: E402
    HELD,
    _printed,
)

admitted = sorted(set(_printed()) - set(HELD))
print(len(admitted), "admitted;", len(HELD), "held", file=sys.stderr)
print("".join(f'        "{t}",\n' for t in admitted), end="")
