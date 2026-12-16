import type { RpgSheetView } from "./api/client";

export type BaseAc = NonNullable<RpgSheetView["base_armor_class"]>;

// Only One Base AC (playing-the-game.md): the calculations a sheet offers,
// each named by the feature it comes from. Shared by setup and the sheet.
export const BASE_AC_LABELS: Record<BaseAc, string> = {
  default: "Default: 10 + Dexterity modifier",
  unarmored_defense:
    "Barbarian Unarmored Defense: 10 + Dexterity and Constitution modifiers, without armor",
  monk_unarmored_defense: "Monk Unarmored Defense, without armor or a Shield",
  draconic_resilience: "Draconic Resilience, without armor",
};
