import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// #231 C24: Heroic Warrior's Heroic Inspiration hidden-roll preference is
// asked by the level that gains it (default: save it), and AC2's subclass
// findings reach the repair request through the sheet's removal control.

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  repairRpgSheet: vi.fn(),
  advanceRpgSheet: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
type Offer = NonNullable<RpgSheetView["offers"]>[number];

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 9,
    experience_points: 64000,
    maximum_hp: 76,
    current_hp: 76,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: true,
    advancement_blockers: [],
    schema_version: 1,
    ...overrides,
  };
}

function offer(heroic: boolean, warrior = false): Offer {
  return {
    class_record_key: "classes.fighter",
    class_level: 10,
    die: "d10",
    fixed_allowed: true,
    rolled_by: "server",
    primal_knowledge_fallback: false,
    heroic_inspiration_preference_offered: heroic,
    heroic_warrior_preference_offered: warrior,
    uncanny_metabolism_preference_offered: false,
    tactical_mind_preference_offered: false,
    schema_version: 1,
  };
}

const GAIN = {
  class_record_key: "classes.fighter",
  level: 10,
  class_level: 10,
  method: "fixed" as const,
  roll: null,
  maximum_from: 76,
  maximum_to: 84,
  current_hp: 76,
  forgo: false,
  schema_version: 1 as const,
};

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

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("Heroic Warrior's hidden-roll preference at the level that gains it", () => {
  it("defaults to saving it and sends nothing unless the reroll is chosen", async () => {
    const eligible = view({ offers: [offer(true)] });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValue({ ...eligible, level_gain: GAIN });
    renderPanel();
    const save = (await screen.findByLabelText("Save it")) as HTMLInputElement;
    expect(save.checked).toBe(true);
    fireEvent.click(screen.getByLabelText("Fixed value"));
    // The preference never blocks review: saving is a complete answer.
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 10" }),
    );
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        class_record_key: "classes.fighter",
        method: "fixed",
        confirm: false,
      }),
    );
  });

  it("sends the reroll on preview and on confirm", async () => {
    const eligible = view({ offers: [offer(true)] });
    const told = {
      ...GAIN,
      heroic_inspiration_hidden_reroll: "reroll_natural_1" as const,
      grants: [
        "Hidden D20 Tests rolling a natural 1 spend Heroic Inspiration to reroll (Heroic Warrior)",
      ],
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: told })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, level: 10, level_gain: told }),
      );
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Spend it to reroll the 1"));
    fireEvent.click(screen.getByLabelText("Fixed value"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 10" }),
    );
    const sent = {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "fixed",
      heroic_inspiration_hidden_reroll: "reroll_natural_1",
    };
    // The review names what the level records before it is confirmed.
    expect(await screen.findByText(/spend Heroic Inspiration/)).toBeTruthy();
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      ...sent,
      confirm: false,
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        ...sent,
        confirm: true,
      }),
    );
  });

  it("asks nothing where the level does not gain it", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ offers: [offer(false)] }));
    renderPanel();
    await screen.findByRole("button", { name: "Review Fighter level 10" });
    expect(screen.queryByText(/Heroic Warrior/)).toBeNull();
    expect(screen.queryByLabelText("Spend it to reroll the 1")).toBeNull();
  });
});

describe("Heroic Warrior's hidden-turn preference at the level that gains it", () => {
  const sent = {
    expected_sheet_revision: 1,
    class_record_key: "classes.fighter",
    method: "fixed",
    confirm: false,
  };

  async function review(decline: boolean) {
    // A Human's reroll choice was made with Resourceful: only this is asked.
    const eligible = view({ offers: [offer(false, true)] });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValue({ ...eligible, level_gain: GAIN });
    renderPanel();
    const gain = (await screen.findByLabelText(
      "Gain Heroic Inspiration",
    )) as HTMLInputElement;
    expect(gain.checked).toBe(true);
    expect(screen.queryByLabelText("Spend it to reroll the 1")).toBeNull();
    if (decline) {
      fireEvent.click(screen.getByLabelText("Start the turn without it"));
    }
    fireEvent.click(screen.getByLabelText("Fixed value"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 10" }),
    );
  }

  it("defaults to gaining it and sends nothing", async () => {
    await review(false);
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, sent),
    );
  });

  it("sends decline when the player chooses it", async () => {
    await review(true);
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        ...sent,
        heroic_warrior_hidden_turn: "decline",
      }),
    );
  });
});

describe("AC2 subclass findings on an established sheet", () => {
  it("offers removal and sends the finding's key in the repair request", async () => {
    const finding = {
      key: "subclass:classes.fighter",
      label: "Champion subclass of Fighter",
      problem:
        "Fighter gains its subclass at level 3; this character is Fighter 2",
      evidence: "Fighter level 3; choose it again then",
      removable: true,
      schema_version: 1 as const,
    };
    const sheet = view({
      level: 2,
      advancement_available: false,
      advancement_blockers: ["Level 3 needs 900 Experience Points."],
      grant_findings: [finding],
    });
    mocks.getRpgSheet.mockResolvedValue(sheet);
    mocks.repairRpgSheet.mockResolvedValue({
      ...sheet,
      proposal: {
        maximum_from: 76,
        maximum_to: 76,
        current_from: 76,
        current_to: 76,
        maximum_reduction: 0,
        held: false,
        grants: [
          `Champion subclass of Fighter removed: ${finding.problem}`,
          "Heroic Warrior's hidden-turn preference cleared: it came with the removed subclass",
        ],
        schema_version: 1,
      },
    });
    renderPanel();
    expect(await screen.findByText(finding.label)).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Remove this from the sheet"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        remove: ["subclass:classes.fighter"],
        confirm: false,
      }),
    );
    expect(
      await screen.findByText(/Champion subclass of Fighter removed/),
    ).toBeTruthy();
    // Not described as proficiencies: a subclass and a preference change.
    expect(screen.getByText("These are put right on the sheet:")).toBeTruthy();
    expect(screen.getByText(/hidden-turn preference cleared/)).toBeTruthy();
    expect(screen.queryByText(/proficiencies and training/)).toBeNull();
  });
});

describe("AC2 missing subclass on an established sheet", () => {
  const PICK = "subclass_pick:classes.fighter:classes.fighter.champion";
  const TURN =
    "subclass_preference:classes.fighter.champion:heroic_warrior_hidden_turn";

  it("sends the pick with an optional preference and shows what is unrecorded", async () => {
    const sheet = view({
      level: 10,
      grant_problems: [
        {
          code: "missing_state",
          path: "classes[classes.fighter].subclass_record_key",
          detail:
            "Fighter 10 has gained its subclass (at level 3); record the subclass chosen",
          schema_version: 1,
        },
      ],
      grant_choices: [
        {
          source: "Fighter",
          kind: "subclass",
          remaining: 1,
          options: [{ key: PICK, label: "Champion", schema_version: 1 }],
          schema_version: 1,
        },
        {
          source: "Fighter subclass Champion",
          kind: "standing preference (optional, with this subclass)",
          remaining: 1,
          options: [
            {
              key: TURN,
              label:
                "Begin hidden turns without taking Heroic Warrior's Heroic Inspiration",
              schema_version: 1,
            },
          ],
          schema_version: 1,
        },
      ],
    });
    const unrecorded =
      "Additional Fighting Style (Fighter 7): a Fighting Style feat of your choice, which this Rules Package does not type well enough to certify is not recorded";
    mocks.getRpgSheet.mockResolvedValue(sheet);
    mocks.repairRpgSheet.mockResolvedValue({
      ...sheet,
      proposal: {
        maximum_from: 76,
        maximum_to: 76,
        current_from: 76,
        current_to: 76,
        maximum_reduction: 0,
        held: false,
        grants: [
          "Fighter subclass Champion chosen",
          "Begin hidden turns without taking Heroic Warrior's Heroic Inspiration",
        ],
        unrecorded: [unrecorded],
        schema_version: 1,
      },
    });
    renderPanel();
    // A subclass, not a proficiency.
    expect(await screen.findByText("Fighter: choose 1 subclass")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Champion"));
    fireEvent.click(screen.getByLabelText(/Begin hidden turns without taking/));
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [PICK, TURN],
        confirm: false,
      }),
    );
    expect(
      await screen.findByText("The sheet cannot record these yet:"),
    ).toBeTruthy();
    expect(screen.getByText(unrecorded)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [PICK, TURN],
        confirm: true,
      }),
    );
  });
});
