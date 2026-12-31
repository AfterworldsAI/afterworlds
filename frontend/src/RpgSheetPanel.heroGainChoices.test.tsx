import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// #231 M2: the hero's level 1–5 choices as the server offers them. Uncanny
// Metabolism's hidden-Initiative preference at Monk 2, the Hunter subclass at
// Ranger 3, then Hunter's Prey's feature option and a feat on the sheet. The
// UI sends only the offered keys; nothing is chosen for the player.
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
type Offer = RpgSheetView["offers"] extends (infer O)[] | undefined ? O : never;

function offer(overrides: Partial<Offer>): Offer {
  return {
    class_record_key: "classes.monk",
    class_level: 2,
    die: "d8",
    fixed_allowed: true,
    rolled_by: "server",
    primal_knowledge_fallback: false,
    heroic_inspiration_preference_offered: false,
    heroic_warrior_preference_offered: false,
    uncanny_metabolism_preference_offered: false,
    tactical_mind_preference_offered: false,
    schema_version: 1,
    ...overrides,
  };
}

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 1,
    experience_points: 300,
    maximum_hp: 9,
    current_hp: 9,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: true,
    advancement_blockers: [],
    schema_version: 1,
    offers: [],
    ...overrides,
  };
}

function gain(
  class_record_key: string,
  level: number,
  extra: Record<string, unknown> = {},
) {
  return {
    class_record_key,
    level,
    class_level: level,
    method: "fixed" as const,
    roll: null,
    maximum_from: 9,
    maximum_to: 15,
    current_hp: 9,
    forgo: false,
    choose: [],
    grants: [`${class_record_key} level ${level} gained`],
    schema_version: 1 as const,
    ...extra,
  };
}

function renderPanel() {
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSheetChanged={vi.fn()}
    />,
  );
}

describe("RpgSheetPanel: the hero's gain choices (#231 M2)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it.each([
    ["saves Metabolism by default", false, {}],
    [
      "uses Metabolism when the player chooses it",
      true,
      { uncanny_metabolism_hidden_initiative: "use" },
    ],
  ])(
    "Monk 2 asks Uncanny Metabolism's hidden-Initiative preference: %s",
    async (_case, use, field) => {
      const monk = view({
        offers: [offer({ uncanny_metabolism_preference_offered: true })],
      });
      const gained = gain("classes.monk", 2, field);
      mocks.getRpgSheet.mockResolvedValue(monk);
      mocks.advanceRpgSheet
        .mockResolvedValueOnce({ ...monk, level_gain: gained })
        .mockResolvedValueOnce(
          view({ sheet_revision: 2, level: 2, level_gain: gained }),
        );
      renderPanel();
      const review = await screen.findByRole("button", {
        name: "Review Monk level 2",
      });
      expect(
        screen.getByText("Uncanny Metabolism: when you roll hidden Initiative"),
      ).toBeTruthy();
      const saved = screen.getByLabelText(
        "Save it for later",
      ) as HTMLInputElement;
      expect(saved.checked).toBe(true); // unset saves it, as the server reads it
      if (use) fireEvent.click(screen.getByLabelText(/Use it whenever/));
      fireEvent.click(review);
      await screen.findByText("classes.monk level 2 gained", { exact: false });
      const sent = {
        expected_sheet_revision: 1,
        class_record_key: "classes.monk",
        method: "fixed",
        ...field,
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
    },
  );

  it.each([
    ["keeps Second Wind by default", false, {}],
    [
      "spends it when the player chooses it",
      true,
      { tactical_mind_hidden_fail: "spend" },
    ],
  ])(
    "Fighter 2 asks Tactical Mind's hidden failed-check preference: %s",
    async (_case, spend, field) => {
      const fighter = view({
        offers: [
          offer({
            class_record_key: "classes.fighter",
            die: "d10",
            tactical_mind_preference_offered: true,
          }),
        ],
      });
      const gained = gain("classes.fighter", 2, field);
      mocks.getRpgSheet.mockResolvedValue(fighter);
      mocks.advanceRpgSheet.mockResolvedValueOnce({
        ...fighter,
        level_gain: gained,
      });
      renderPanel();
      const review = await screen.findByRole("button", {
        name: "Review Fighter level 2",
      });
      expect(
        screen.getByText("Tactical Mind: when a hidden ability check fails"),
      ).toBeTruthy();
      const kept = screen.getByLabelText(
        "Keep Second Wind",
      ) as HTMLInputElement;
      expect(kept.checked).toBe(true); // unset keeps it, as the server reads it
      if (spend) fireEvent.click(screen.getByLabelText(/Spend a Second Wind/));
      fireEvent.click(review);
      await screen.findByText("classes.fighter level 2 gained", {
        exact: false,
      });
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        class_record_key: "classes.fighter",
        method: "fixed",
        ...field,
        confirm: false,
      });
    },
  );

  it("Ranger 3 sends the Hunter subclass the offer lists", async () => {
    const ranger = view({
      level: 2,
      offers: [
        offer({
          class_record_key: "classes.ranger",
          class_level: 3,
          die: "d10",
          subclass_options: ["classes.ranger.hunter"],
        }),
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(ranger);
    mocks.advanceRpgSheet.mockResolvedValueOnce({
      ...ranger,
      level_gain: gain("classes.ranger", 3, {
        subclass: "classes.ranger.hunter",
      }),
    });
    renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Ranger level 3",
    });
    fireEvent.click(screen.getByLabelText("Hunter"));
    fireEvent.click(review);
    await screen.findByText("classes.ranger level 3 gained", { exact: false });
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.ranger",
      method: "fixed",
      subclass: "classes.ranger.hunter",
      confirm: false,
    });
  });

  it("offers Hunter's Prey and a feat on the sheet, not as proficiencies", async () => {
    const PREY = (o: string) =>
      `feature_option:classes.ranger.hunter.hunters_prey:hunters_prey:${o}`;
    const FEAT = "feat_legality:feat:level_4:feats.alert";
    mocks.getRpgSheet.mockResolvedValue(
      view({
        level: 4,
        advancement_available: false,
        grant_choices: [
          {
            source: "Hunters Prey",
            kind: "feature option",
            remaining: 1,
            options: [
              {
                key: PREY("colossus_slayer"),
                label: "Colossus Slayer",
                schema_version: 1,
              },
              {
                key: PREY("horde_breaker"),
                label: "Horde Breaker",
                schema_version: 1,
              },
            ],
            schema_version: 1,
          },
          {
            source: "Ranger 4",
            kind: "feat",
            remaining: 1,
            options: [{ key: FEAT, label: "Alert", schema_version: 1 }],
            schema_version: 1,
          },
        ],
      }),
    );
    mocks.repairRpgSheet.mockResolvedValue(view({ level: 4 }));
    renderPanel();
    expect(
      await screen.findByText("Hunters Prey: choose 1 feature option"),
    ).toBeTruthy();
    expect(screen.getByText("Ranger 4: choose 1 feat")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Colossus Slayer"));
    // One option per feature.
    expect(
      (screen.getByLabelText("Horde Breaker") as HTMLInputElement).disabled,
    ).toBe(true);
    fireEvent.click(screen.getByLabelText("Alert"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    await vi.waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [PREY("colossus_slayer"), FEAT],
        confirm: false,
      }),
    );
  });
});
