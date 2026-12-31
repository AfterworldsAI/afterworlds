import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// #231 M2: a level that newly opens a choice the sheet's gate requires (a
// further Weapon Mastery kind at Fighter 4) is offered it with the level;
// the level cannot be reviewed until it is made, and its key is sent in
// `choose` on preview and confirm.
const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  repairRpgSheet: vi.fn(),
  advanceRpgSheet: vi.fn(),
  setRpgPrimalPreference: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
const KIND = (k: string) =>
  `weapon_mastery:classes.fighter.weapon_mastery:weapon_mastery:equipment.weapons.${k}`;

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 3,
    experience_points: 2700,
    maximum_hp: 28,
    current_hp: 28,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: true,
    advancement_blockers: [],
    schema_version: 1,
    offers: [
      {
        class_record_key: "classes.fighter",
        class_level: 4,
        die: "d10",
        fixed_allowed: true,
        rolled_by: "server",
        primal_knowledge_fallback: false,
        heroic_inspiration_preference_offered: false,
        heroic_warrior_preference_offered: false,
        uncanny_metabolism_preference_offered: false,
        tactical_mind_preference_offered: false,
        gain_choices: [
          {
            source: "Fighter Weapon Mastery",
            kind: "weapon mastery kind",
            remaining: 1,
            options: [
              { key: KIND("dagger"), label: "Dagger", schema_version: 1 },
              { key: KIND("flail"), label: "Flail", schema_version: 1 },
            ],
            schema_version: 1,
          },
        ],
        schema_version: 1,
      },
    ],
    ...overrides,
  };
}

describe("RpgSheetPanel: choices a level opens (#231 M2)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("asks for Fighter 4's further kind before review and sends it in choose", async () => {
    const gain = {
      class_record_key: "classes.fighter",
      level: 4,
      class_level: 4,
      method: "fixed" as const,
      roll: null,
      maximum_from: 28,
      maximum_to: 35,
      current_hp: 28,
      forgo: false,
      choose: [KIND("flail")],
      grants: [
        "Weapon Mastery equipment.weapons.flail chosen at classes.fighter.weapon_mastery/weapon_mastery",
      ],
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(view());
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...view(), level_gain: gain })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, level: 4, offers: [], level_gain: gain }),
      );
    render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    const review = await screen.findByRole("button", {
      name: "Review Fighter level 4",
    });
    expect(
      screen.getByText(
        "Fighter Weapon Mastery: choose 1 weapon mastery kind with this level",
      ),
    ).toBeTruthy();
    // Nothing is sent until the kind is chosen; a second cannot be ticked.
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Flail"));
    expect((screen.getByLabelText("Dagger") as HTMLInputElement).disabled).toBe(
      true,
    );
    expect((review as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(review);
    await screen.findByText(/Weapon Mastery equipment.weapons.flail chosen/);
    const sent = {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "fixed",
      choose: [KIND("flail")],
    };
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      ...sent,
      confirm: false,
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    await screen.findByRole("status");
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      ...sent,
      confirm: true,
    });
  });
});
