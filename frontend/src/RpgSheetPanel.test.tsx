import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "./api/client";
import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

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
// Both reasons, as on a binding without C14's typed table; on C14 only the award reason remains.
const BLOCKERS = [
  "Level 3 needs 900 Experience Points; this character has 0. Experience Points are awarded by the GameMaster in play.",
];

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 2,
    experience_points: 0,
    maximum_hp: 18,
    current_hp: 18,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: BLOCKERS,
    schema_version: 1,
    ...overrides,
  };
}

const UNEVIDENCED = view({
  maximum_hp: 7,
  current_hp: 7,
  problems: [
    {
      code: "missing_state",
      path: "hit_point_gains",
      detail: "record how each level's Hit Points were gained",
      schema_version: 1,
    },
  ],
  asks: [
    {
      level: 1,
      class_record_key: "classes.fighter",
      die: null,
      fixed_allowed: true,
      schema_version: 1,
    },
    {
      level: 2,
      class_record_key: "classes.fighter",
      die: "d10",
      fixed_allowed: true,
      schema_version: 1,
    },
  ],
});

const PROPOSAL = {
  maximum_from: 7,
  maximum_to: 19,
  current_from: 7,
  current_to: 7,
  maximum_reduction: 0,
  held: false,
  schema_version: 1 as const,
};

function renderPanel(disabled = false) {
  const onSheetChanged = vi.fn();
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={disabled}
      onSheetChanged={onSheetChanged}
    />,
  );
  return onSheetChanged;
}

function refusal(status: number, code: string, message: string, problems = "") {
  return new ApiRequestError(status, {
    error_code: code as never,
    message,
    detail: problems ? { problems } : null,
    schema_version: 1,
  });
}

describe("RpgSheetPanel (CRD Issue 15d, AC2)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("says why no level can be gained and offers no way to gain one", async () => {
    mocks.getRpgSheet.mockResolvedValue(view());
    renderPanel();
    expect(await screen.findByText("Not available yet.")).toBeTruthy();
    for (const reason of BLOCKERS)
      expect(screen.getByText(reason)).toBeTruthy();
    expect(screen.getByText(/18 matches this character/)).toBeTruthy();
    // A legal sheet has nothing to repair, and there is no level-up control.
    expect(screen.queryAllByRole("button")).toEqual([]);
    expect(mocks.repairRpgSheet).not.toHaveBeenCalled();
  });

  it("gains an eligible level: previews without a roll, then confirms", async () => {
    const eligible = view({
      level: 1,
      experience_points: 300,
      maximum_hp: 11,
      current_hp: 4,
      advancement_available: true,
      advancement_blockers: [],
      next_level_at: 300,
      reached_level: 2,
      offers: [
        {
          class_record_key: "classes.fighter",
          class_level: 2,
          die: "d10",
          fixed_allowed: true,
          rolled_by: "server",
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          schema_version: 1,
        },
      ],
    });
    const gain = {
      class_record_key: "classes.fighter",
      level: 2,
      class_level: 2,
      method: "rolled" as const,
      roll: null,
      maximum_from: 11,
      maximum_to: null,
      current_hp: 4,
      forgo: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: gain })
      .mockResolvedValueOnce(
        view({
          sheet_revision: 2,
          maximum_hp: 20,
          current_hp: 4,
          level_gain: { ...gain, roll: 7, maximum_to: 20 },
        }),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(await screen.findByLabelText("Roll d10"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 2" }),
    );
    await screen.findByText(
      /rises by the die the server rolls when you confirm/,
    );
    expect(screen.getByText(/Current Hit Points stay 4\./)).toBeTruthy();
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "rolled",
      confirm: false,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Level 2 gained. The die rolled 7. Hit Point maximum is now 20.",
    );
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "rolled",
      confirm: true,
    });
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
  });

  it("takes a first Weapon Mastery's kinds with the level and sends them on preview and confirm", async () => {
    const eligible = view({
      level: 1,
      experience_points: 300,
      maximum_hp: 9,
      current_hp: 9,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 1,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          weapon_mastery_count: 2,
          weapon_mastery_options: [
            "equipment.weapons.club",
            "equipment.weapons.greataxe",
            "equipment.weapons.handaxe",
          ],
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          schema_version: 1,
        },
      ],
    });
    const picks = ["equipment.weapons.greataxe", "equipment.weapons.handaxe"];
    const gain = {
      class_record_key: "classes.barbarian",
      level: 2,
      class_level: 1,
      method: "fixed" as const,
      roll: null,
      maximum_from: 9,
      maximum_to: 17,
      current_hp: 9,
      weapon_mastery: picks,
      forgo: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: gain })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, maximum_hp: 17, level_gain: gain }),
      );
    const onSheetChanged = renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Barbarian level 1",
    });
    // Two kinds exactly: nothing is sent until both are chosen, and a third
    // cannot be ticked.
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Greataxe"));
    fireEvent.click(screen.getByLabelText("Handaxe"));
    expect((screen.getByLabelText("Club") as HTMLInputElement).disabled).toBe(
      true,
    );
    expect((review as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(review);
    await screen.findByText(/Weapon Mastery: Greataxe, Handaxe\./);
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: false,
      weapon_mastery: picks,
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    await screen.findByRole("status");
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: true,
      weapon_mastery: picks,
    });
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
  });

  it("takes Barbarian 3's subclass and the Owner's exchange of an earlier choice, shown before confirming", async () => {
    const option = (key: string, label: string) => ({
      key,
      label,
      schema_version: 1 as const,
    });
    const eligible = view({
      experience_points: 900,
      maximum_hp: 25,
      current_hp: 25,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 3,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          subclass_options: ["classes.barbarian.path_of_the_berserker"],
          primal_knowledge_options: [],
          primal_knowledge_exchanges: [
            {
              key: "nature",
              label: "Nature proficiency from classes.ranger/core_traits",
              choice: "classes.ranger/core_traits",
              first: true,
              then: [],
              replacements: [
                option(
                  "insight",
                  "Insight proficiency for classes.ranger/core_traits",
                ),
              ],
              schema_version: 1,
            },
          ],
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          schema_version: 1,
        },
      ],
    });
    const grants = [
      "Barbarian subclass Path of the Berserker chosen",
      "Nature proficiency from classes.ranger/core_traits moved to Primal Knowledge",
      "Insight proficiency from classes.ranger/core_traits chosen in its place",
    ];
    const gain = {
      class_record_key: "classes.barbarian",
      level: 3,
      class_level: 3,
      method: "fixed" as const,
      roll: null,
      maximum_from: 25,
      maximum_to: 32,
      current_hp: 25,
      grants,
      forgo: false,
      schema_version: 1 as const,
    };
    const sent = {
      subclass: "classes.barbarian.path_of_the_berserker",
      exchange: { relinquish: "nature", replacement: "insight" },
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: gain })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, level: 3, level_gain: gain }),
      );
    renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Barbarian level 3",
    });
    // Nothing is sent until the subclass, the pick that moves and its new
    // skill are all chosen.
    fireEvent.click(screen.getByLabelText("Path of the berserker"));
    fireEvent.click(
      screen.getByLabelText(
        "Nature proficiency from classes.ranger/core_traits",
      ),
    );
    expect((review as HTMLButtonElement).disabled).toBe(true);
    // The replacement step names the choice that changes.
    expect(
      screen.getByText(
        "Then choose a new skill in place of Nature proficiency from classes.ranger/core_traits",
      ),
    ).toBeTruthy();
    fireEvent.click(
      screen.getByLabelText(
        "Insight proficiency for classes.ranger/core_traits",
      ),
    );
    fireEvent.click(review);
    for (const line of grants)
      expect(await screen.findByText(line)).toBeTruthy();
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: false,
      ...sent,
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    await screen.findByRole("status");
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: true,
      ...sent,
    });
  });

  it("offers narrower domains or forgoing when no chain yields a skill, with no free text", async () => {
    const domain = (skill: string, text: string) => ({
      skill,
      domain: text,
      schema_version: 1 as const,
    });
    const eligible = view({
      experience_points: 900,
      maximum_hp: 25,
      current_hp: 25,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 3,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          subclass_options: ["classes.barbarian.path_of_the_berserker"],
          primal_knowledge_fallback: true,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          primal_knowledge_specialize: [
            domain("survival", "Tracking"),
            domain("survival", "Weather signs"),
            domain("nature", "Wild plants and fungi"),
          ],
          schema_version: 1,
        },
      ],
    });
    const gain = {
      class_record_key: "classes.barbarian",
      level: 3,
      class_level: 3,
      method: "fixed" as const,
      roll: null,
      maximum_from: 25,
      maximum_to: 32,
      current_hp: 25,
      grants: [
        "Barbarian subclass Path of the Berserker chosen",
        "Tracking chosen as a survival specialty for Primal Knowledge (no new skill was left to give): the GameMaster grants deeper knowledge of it in play, and checks use the usual survival modifier",
      ],
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValueOnce({
      ...eligible,
      level_gain: gain,
    });
    renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Barbarian level 3",
    });
    // The player chooses among the domains offered; none is typed.
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(screen.getByLabelText("Path of the berserker"));
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Tracking (Survival)"));
    fireEvent.click(review);
    for (const line of gain.grants)
      expect(await screen.findByText(line)).toBeTruthy();
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: false,
      subclass: "classes.barbarian.path_of_the_berserker",
      specialization: { skill: "survival", domain: "Tracking", forgo: false },
    });
  });

  it("sends forgoing alone when the player forgoes Primal Knowledge's choice", async () => {
    const eligible = view({
      experience_points: 900,
      maximum_hp: 25,
      current_hp: 25,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 3,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          subclass_options: ["classes.barbarian.path_of_the_berserker"],
          primal_knowledge_fallback: true,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          primal_knowledge_specialize: [
            { skill: "survival", domain: "Tracking", schema_version: 1 },
          ],
          schema_version: 1,
        },
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValueOnce({
      ...eligible,
      level_gain: {
        class_record_key: "classes.barbarian",
        level: 3,
        class_level: 3,
        method: "fixed",
        roll: null,
        maximum_from: 25,
        maximum_to: 32,
        current_hp: 25,
        grants: [],
        schema_version: 1,
      },
    });
    renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Barbarian level 3",
    });
    fireEvent.click(screen.getByLabelText("Path of the berserker"));
    fireEvent.click(screen.getByLabelText("Tracking (Survival)"));
    fireEvent.click(screen.getByLabelText("Forgo this choice"));
    fireEvent.click(review);
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        class_record_key: "classes.barbarian",
        method: "fixed",
        confirm: false,
        subclass: "classes.barbarian.path_of_the_berserker",
        specialization: { forgo: true },
      }),
    );
  });

  it("builds a linked exchange step by step and sends the whole chain once", async () => {
    const option = (key: string, label: string) => ({
      key,
      label,
      schema_version: 1 as const,
    });
    const ranger = "classes.ranger/core_traits";
    const skilled = "feats.skilled/skilled (choice skilled-1)";
    const skillful = "character_origins.human/skillful";
    const node = (
      key: string,
      label: string,
      choice: string,
      first: boolean,
      then: string[],
      replacements: ReturnType<typeof option>[],
    ) => ({
      key,
      label,
      choice,
      first,
      then,
      replacements,
      schema_version: 1 as const,
    });
    const eligible = view({
      experience_points: 2700,
      maximum_hp: 30,
      current_hp: 30,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 3,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          subclass_options: ["classes.barbarian.path_of_the_berserker"],
          primal_knowledge_options: [],
          primal_knowledge_exchanges: [
            node(
              "nature",
              `Nature proficiency from ${ranger}`,
              ranger,
              true,
              ["stealth", "survival", "perception"],
              [],
            ),
            node(
              "survival",
              `Survival proficiency from ${ranger}`,
              ranger,
              true,
              ["stealth"],
              [],
            ),
            node(
              "stealth",
              `Stealth proficiency from ${skilled}`,
              skilled,
              false,
              ["nature"],
              [option("arcana", `Arcana proficiency for ${skilled}`)],
            ),
            // Its only onward pick is of the Ranger's choice, which a chain
            // from Nature has already changed: a dead end there.
            node(
              "perception",
              `Perception proficiency from ${skillful}`,
              skillful,
              false,
              ["survival"],
              [],
            ),
          ],
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          schema_version: 1,
        },
      ],
    });
    const grants = [
      "Barbarian subclass Path of the Berserker chosen",
      `Nature proficiency from ${ranger} moved to Primal Knowledge`,
      `Stealth proficiency from ${skilled} moved to ${ranger}`,
      `Arcana proficiency from ${skilled} chosen in its place`,
    ];
    const gain = {
      class_record_key: "classes.barbarian",
      level: 4,
      class_level: 3,
      method: "fixed" as const,
      roll: null,
      maximum_from: 30,
      maximum_to: 37,
      current_hp: 30,
      grants,
      forgo: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: gain })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, level: 4, level_gain: gain }),
      );
    renderPanel();
    const review = await screen.findByRole("button", {
      name: "Review Barbarian level 3",
    });
    fireEvent.click(screen.getByLabelText("Path of the berserker"));
    // A pick that moves only into another choice is not offered first.
    expect(
      screen.queryByLabelText(`Stealth proficiency from ${skilled}`),
    ).toBeNull();
    fireEvent.click(screen.getByLabelText(`Nature proficiency from ${ranger}`));
    // The Ranger's choice is already changed, and Perception leads only back
    // to it: neither is offered as the next move.
    expect(
      screen.queryByLabelText(`Move Survival proficiency from ${ranger}`),
    ).toBeNull();
    expect(
      screen.queryByLabelText(`Move Perception proficiency from ${skillful}`),
    ).toBeNull();
    fireEvent.click(
      screen.getByLabelText(`Move Stealth proficiency from ${skilled}`),
    );
    expect((review as HTMLButtonElement).disabled).toBe(true);
    expect(
      screen.getByText(
        `Then choose a new skill in place of Stealth proficiency from ${skilled}`,
      ),
    ).toBeTruthy();
    // Nature's choice is already changed: it is not offered again.
    expect(
      screen.queryAllByLabelText(`Move Nature proficiency from ${ranger}`),
    ).toHaveLength(0);
    fireEvent.click(screen.getByLabelText(`Arcana proficiency for ${skilled}`));
    fireEvent.click(review);
    for (const line of grants)
      expect(await screen.findByText(line)).toBeTruthy();
    const sent = {
      subclass: "classes.barbarian.path_of_the_berserker",
      exchange: {
        relinquish: "nature",
        chain: ["stealth"],
        replacement: "arcana",
      },
    };
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: false,
      ...sent,
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    await screen.findByRole("status");
    expect(mocks.advanceRpgSheet).toHaveBeenCalledTimes(2);
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.barbarian",
      method: "fixed",
      confirm: true,
      ...sent,
    });
  });

  it("with the player's dice, requests the roll first and sends the result once", async () => {
    const eligible = view({
      level: 1,
      experience_points: 300,
      maximum_hp: 11,
      current_hp: 11,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.fighter",
          class_level: 2,
          die: "d10",
          fixed_allowed: true,
          rolled_by: "player",
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          schema_version: 1,
        },
      ],
    });
    const request = {
      class_record_key: "classes.fighter",
      class_level: 2,
      level: 2,
      die: "d10",
      event_id: "pending-1",
      forgo: false,
      schema_version: 1 as const,
    };
    const gain = {
      class_record_key: "classes.fighter",
      level: 2,
      class_level: 2,
      method: "rolled" as const,
      roll: null,
      maximum_from: 11,
      maximum_to: null,
      current_hp: 11,
      forgo: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet
      .mockResolvedValueOnce({ ...eligible, level_gain: gain })
      .mockResolvedValueOnce({ ...eligible, die_request: request })
      .mockResolvedValueOnce(
        view({
          sheet_revision: 2,
          maximum_hp: 16,
          current_hp: 11,
          level_gain: { ...gain, roll: 4, maximum_to: 16 },
        }),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(await screen.findByLabelText("Roll d10 yourself"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 2" }),
    );
    await screen.findByText(/rises by the die you roll after confirming/);
    fireEvent.click(screen.getByRole("button", { name: "Confirm level" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Roll your d10 and send the result.",
    );
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "rolled",
      confirm: true,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();
    // Only the result is asked for now: no offer, no fixed value.
    expect(screen.queryByLabelText("Fixed value")).toBeNull();
    fireEvent.change(
      screen.getByLabelText("Or the face you rolled with a physical d10"),
      { target: { value: "4" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Send result" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Level 2 gained. The die rolled 4. Hit Point maximum is now 16.",
    );
    expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "rolled",
      confirm: true,
      roll: 4,
    });
    expect(mocks.advanceRpgSheet).toHaveBeenCalledTimes(3);
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
  });

  it("retries a failed digital die send with the same face, keeping drafts and the held notice", async () => {
    const request = {
      class_record_key: "classes.fighter",
      class_level: 2,
      level: 2,
      die: "d10",
      event_id: "pending-1",
      forgo: false,
      schema_version: 1 as const,
    };
    const waiting = {
      ...UNEVIDENCED,
      die_request: request,
      correction_held: true,
    };
    // Face 6 first; a second draw would land on 3.
    const random = vi
      .spyOn(globalThis.crypto, "getRandomValues")
      .mockImplementationOnce(<T extends ArrayBufferView | null>(a: T): T => {
        (a as unknown as Uint32Array)[0] = 5;
        return a;
      })
      .mockImplementation(<T extends ArrayBufferView | null>(a: T): T => {
        (a as unknown as Uint32Array)[0] = 2;
        return a;
      });
    mocks.getRpgSheet.mockResolvedValue(waiting);
    mocks.advanceRpgSheet
      .mockRejectedValueOnce(new Error("Network down"))
      .mockResolvedValueOnce(
        view({
          sheet_revision: 2,
          level_gain: {
            class_record_key: "classes.fighter",
            level: 2,
            class_level: 2,
            method: "rolled",
            roll: 6,
            maximum_from: 11,
            maximum_to: 18,
            current_hp: 11,
            forgo: false,
            schema_version: 1,
          },
        }),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(await screen.findByLabelText("Rolled d10"));
    const draft = screen.getByLabelText(
      "d10 result for level 2, before modifiers",
    ) as HTMLInputElement;
    fireEvent.change(draft, { target: { value: "7" } });

    fireEvent.click(screen.getByRole("button", { name: "Roll d10" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Network down");
    const retry = await screen.findByRole("button", {
      name: "Send the 6 rolled again",
    });
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalledTimes(2));
    // The held face replaces the physical entry; drafts and held notice stay.
    expect(
      screen.queryByLabelText("Or the face you rolled with a physical d10"),
    ).toBeNull();
    expect(draft.value).toBe("7");
    expect(screen.getByText(/waiting for the GameMaster/)).toBeTruthy();
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(retry);
    expect((await screen.findByRole("status")).textContent).toBe(
      "Level 2 gained. The die rolled 6. Hit Point maximum is now 18.",
    );
    const sent = {
      expected_sheet_revision: 1,
      class_record_key: "classes.fighter",
      method: "rolled",
      confirm: true,
      roll: 6,
    };
    expect(mocks.advanceRpgSheet).toHaveBeenNthCalledWith(1, STORY, sent);
    expect(mocks.advanceRpgSheet).toHaveBeenNthCalledWith(2, STORY, sent);
    expect(random).toHaveBeenCalledTimes(1);
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    random.mockRestore();
  });

  describe("a digital face kept through a reload", () => {
    const D10 = {
      class_record_key: "classes.fighter",
      class_level: 2,
      level: 2,
      die: "d10",
      event_id: "pending-1",
      forgo: false,
      schema_version: 1 as const,
    };
    const GAINED = view({
      sheet_revision: 3,
      level_gain: {
        class_record_key: "classes.fighter",
        level: 2,
        class_level: 2,
        method: "rolled",
        roll: 6,
        maximum_from: 11,
        maximum_to: 18,
        current_hp: 11,
        forgo: false,
        schema_version: 1,
      },
    });
    // Face 6 on the first draw; any later draw would land on 3.
    function rng() {
      return vi
        .spyOn(globalThis.crypto, "getRandomValues")
        .mockImplementationOnce(<T extends ArrayBufferView | null>(a: T): T => {
          (a as unknown as Uint32Array)[0] = 5;
          return a;
        })
        .mockImplementation(<T extends ArrayBufferView | null>(a: T): T => {
          (a as unknown as Uint32Array)[0] = 2;
          return a;
        });
    }
    async function drawAndFail() {
      mocks.getRpgSheet.mockResolvedValue(view({ die_request: D10 }));
      mocks.advanceRpgSheet.mockRejectedValueOnce(new Error("Network down"));
      renderPanel();
      fireEvent.click(await screen.findByRole("button", { name: "Roll d10" }));
      await screen.findByRole("button", { name: "Send the 6 rolled again" });
      await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalledTimes(2));
      cleanup();
    }

    it("sends the original face after a failed send and a remount, with no second draw", async () => {
      const random = rng();
      await drawAndFail();
      // The same request at a later revision (an unrelated sheet change).
      mocks.getRpgSheet.mockResolvedValue(
        view({ sheet_revision: 2, die_request: D10 }),
      );
      mocks.advanceRpgSheet.mockResolvedValueOnce(GAINED);
      renderPanel();
      const retry = await screen.findByRole("button", {
        name: "Send the 6 rolled again",
      });
      // No fresh draw and no manual substitute is offered.
      expect(screen.queryByRole("button", { name: "Roll d10" })).toBeNull();
      expect(
        screen.queryByLabelText("Or the face you rolled with a physical d10"),
      ).toBeNull();
      fireEvent.click(retry);
      await screen.findByText(/Level 2 gained. The die rolled 6/);
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 2,
        class_record_key: "classes.fighter",
        method: "rolled",
        confirm: true,
        roll: 6,
      });
      expect(random).toHaveBeenCalledTimes(1);
      // Consumed: nothing of it is left behind.
      await waitFor(() => expect(sessionStorage.length).toBe(0));
      random.mockRestore();
    });

    it("never sends a kept face for another request with the same class, level and die", async () => {
      const random = rng();
      await drawAndFail();
      // A replacement request (e.g. on a replacement sheet): alike in every
      // field but its stored event.
      const replacement = { ...D10, event_id: "pending-2" };
      mocks.getRpgSheet.mockResolvedValue(view({ die_request: replacement }));
      mocks.advanceRpgSheet.mockResolvedValueOnce(GAINED);
      renderPanel();
      const roll = await screen.findByRole("button", { name: "Roll d10" });
      expect(
        screen.queryByRole("button", { name: "Send the 6 rolled again" }),
      ).toBeNull();
      expect(
        screen.getByLabelText("Or the face you rolled with a physical d10"),
      ).toBeTruthy();
      await waitFor(() => expect(sessionStorage.length).toBe(0));
      // Its own roll is a fresh draw (3), never the earlier request's 6.
      fireEvent.click(roll);
      await waitFor(() =>
        expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
          expected_sheet_revision: 1,
          class_record_key: "classes.fighter",
          method: "rolled",
          confirm: true,
          roll: 3,
        }),
      );
      expect(random).toHaveBeenCalledTimes(2);
      random.mockRestore();
    });

    it("keeps each story's face apart", async () => {
      const random = rng();
      await drawAndFail();
      const other = "22222222-2222-2222-2222-222222222222";
      mocks.getRpgSheet.mockResolvedValue(view({ die_request: D10 }));
      render(
        <RpgSheetPanel
          storyId={other}
          refreshKey={0}
          disabled={false}
          onSheetChanged={vi.fn()}
        />,
      );
      expect(
        await screen.findByRole("button", { name: "Roll d10" }),
      ).toBeTruthy();
      // The first story's face is still kept for its own request.
      expect(sessionStorage.length).toBe(1);
      random.mockRestore();
    });

    // The Storage sessionStorage really inherits from: under Node's own Web
    // Storage the global `Storage.prototype` is another class, and a spy on
    // it would never fire.
    const sessionProto = () => Object.getPrototypeOf(sessionStorage) as Storage;
    it.each([
      [
        "a full store",
        "setItem",
        (): never => {
          throw new DOMException("full", "QuotaExceededError");
        },
      ],
      // Accepted but not kept: only the read-back can tell.
      ["a store that drops the write", "setItem", (): undefined => undefined],
      [
        "a store that cannot be read",
        "getItem",
        (): never => {
          throw new DOMException("denied", "SecurityError");
        },
      ],
    ] as const)(
      "refuses a digital roll it cannot keep (%s), sending and showing nothing",
      async (_case, method, fault) => {
        const random = rng();
        mocks.getRpgSheet.mockResolvedValue(view({ die_request: D10 }));
        renderPanel();
        const roll = await screen.findByRole("button", { name: "Roll d10" });
        const store = vi
          .spyOn(sessionProto(), method)
          .mockImplementation(fault as () => never);
        fireEvent.click(roll);
        expect((await screen.findByRole("alert")).textContent).toMatch(
          /cannot keep a digital roll/,
        );
        // The fault was really met, so the refusal is the panel's answer to it.
        expect(store).toHaveBeenCalled();
        expect(random).toHaveBeenCalledTimes(1);
        expect(mocks.advanceRpgSheet).not.toHaveBeenCalled();
        // No face was shown or kept; the physical entry stays open.
        expect(screen.queryByText(/rolled again/)).toBeNull();
        expect(screen.queryByText(/\b6\b/)).toBeNull();
        expect(screen.getByRole("button", { name: "Roll d10" })).toBeTruthy();
        expect(
          screen.getByLabelText("Or the face you rolled with a physical d10"),
        ).toBeTruthy();
        store.mockRestore();
        random.mockRestore();
        expect(sessionStorage.length).toBe(0);
      },
    );
  });

  it("keeps an open held-correction review when a die send fails", async () => {
    const request = {
      class_record_key: "classes.fighter",
      class_level: 2,
      level: 2,
      die: "d10",
      event_id: "pending-1",
      forgo: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSheet.mockResolvedValue(
      view({
        die_request: request,
        proposal: { ...PROPOSAL, maximum_reduction: 19, held: true },
      }),
    );
    mocks.advanceRpgSheet.mockRejectedValueOnce(new Error("Network down"));
    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review repair" }),
    );
    fireEvent.change(
      screen.getByLabelText("Or the face you rolled with a physical d10"),
      { target: { value: "4" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Send result" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Network down");
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalledTimes(2));
    expect(
      screen.getByRole("button", { name: "Send to the GameMaster" }),
    ).toBeTruthy();
  });

  it("shows why an offered level cannot be gained and offers no control", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({
        experience_points: 900,
        advancement_available: true,
        advancement_blockers: [],
        offers: [
          {
            class_record_key: "classes.wizard",
            class_level: 3,
            die: "d6",
            fixed_allowed: true,
            rolled_by: "server",
            refusal: "Level 3 in this class brings a subclass.",
            primal_knowledge_fallback: false,
            heroic_inspiration_preference_offered: false,
            heroic_warrior_preference_offered: false,
            uncanny_metabolism_preference_offered: false,
            tactical_mind_preference_offered: false,
            schema_version: 1,
          },
        ],
      }),
    );
    renderPanel();
    expect(
      await screen.findByText(/Wizard level 3: Level 3 in this class brings/),
    ).toBeTruthy();
    expect(screen.queryAllByRole("button")).toEqual([]);
  });

  it("previews the evidence, then saves exactly what was reviewed", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNEVIDENCED, proposal: PROPOSAL })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, maximum_hp: 19, current_hp: 7 }),
      );
    const onSheetChanged = renderPanel();
    const reviewButton = (await screen.findByRole("button", {
      name: "Review repair",
    })) as HTMLButtonElement;
    // The player chooses for every rolled level before anything is sent.
    expect(reviewButton.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Rolled d10"));
    const result = screen.getByLabelText(
      "d10 result for level 2, before modifiers",
    );
    fireEvent.change(result, { target: { value: "11" } });
    expect(reviewButton.disabled).toBe(true); // not a d10 result
    fireEvent.change(result, { target: { value: "7" } });
    fireEvent.click(reviewButton);

    const evidence = [{ method: "level_1" }, { method: "rolled", roll: 7 }];
    await screen.findByText(/Hit Point maximum: 7 becomes 19\./);
    expect(screen.getByText(/Current Hit Points stays 7\./)).toBeTruthy();
    expect(screen.queryByText(/reduced this character's maximum/)).toBeNull();
    expect(
      screen.getByText(/Nothing else on the sheet changes\./),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(1);
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: evidence,
      confirm: false,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: evidence,
      confirm: true,
    });
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/19 matches this character/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
  });

  it("offers the fixed value and corrects a maximum from recorded evidence", async () => {
    const wrong = view({
      maximum_hp: 30,
      current_hp: 25,
      problems: [
        {
          code: "inconsistent",
          path: "hit_points.maximum",
          detail: "maximum 30 is not the 18 this build states",
          schema_version: 1,
        },
      ],
      proposal: {
        ...PROPOSAL,
        maximum_from: 30,
        maximum_to: 18,
        current_from: 25,
        // A recorded reduction of 10 keeps: 18 - 10 = 8, not 18.
        current_to: 8,
        maximum_reduction: 10,
      },
    });
    mocks.getRpgSheet.mockResolvedValue(wrong);
    mocks.repairRpgSheet.mockResolvedValue(view({ sheet_revision: 2 }));
    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review repair" }),
    );
    // Reviewing recorded evidence needs no request; nothing is written yet.
    expect(screen.getByText(/Hit Point maximum: 30 becomes 18\./)).toBeTruthy();
    expect(screen.getByText(/Current Hit Points: 25 becomes 8\./)).toBeTruthy();
    expect(
      screen.getByText(
        /reduced this character's maximum by 10, so they can have at most 8 Hit Points until it ends\./,
      ),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await screen.findByRole("status");
    expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      confirm: true,
    });
  });

  it("names proficiency faults and previews the grants a repair puts right", async () => {
    const faulty = view({
      grant_problems: [
        {
          code: "missing_state",
          path: "armor_training",
          detail:
            "classes.fighter/core_traits grants heavy training, which is not recorded",
          schema_version: 1,
        },
      ],
      proposal: {
        ...PROPOSAL,
        maximum_from: 11,
        maximum_to: 11,
        current_from: 11,
        current_to: 11,
        grants: ["heavy training from classes.fighter/core_traits added"],
      },
    });
    mocks.getRpgSheet.mockResolvedValue(faulty);
    renderPanel();
    expect(
      await screen.findByText(/grants heavy training, which is not recorded/),
    ).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    expect(
      screen.getByText("heavy training from classes.fighter/core_traits added"),
    ).toBeTruthy();
    expect(screen.getByText("Nothing else on the sheet changes.")).toBeTruthy();
    expect(mocks.repairRpgSheet).not.toHaveBeenCalled();
  });

  it("offers no applied grant repair again once it is confirmed", async () => {
    const applied = {
      ...PROPOSAL,
      maximum_from: 11,
      maximum_to: 11,
      current_from: 11,
      current_to: 11,
      grants: ["heavy training from classes.fighter/core_traits added"],
    };
    const faulty = view({
      grant_problems: [
        {
          code: "missing_state",
          path: "armor_training",
          detail:
            "classes.fighter/core_traits grants heavy training, which is not recorded",
          schema_version: 1,
        },
      ],
      proposal: applied,
    });
    mocks.getRpgSheet.mockResolvedValue(faulty);
    // As the API answers: the preview, then the saved sheet carrying the
    // proposal it just applied.
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...faulty, proposal: applied })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, grant_problems: [], proposal: applied }),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review sheet changes" }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm repair" }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    expect(
      screen.queryByRole("button", { name: "Review sheet changes" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Review repair" })).toBeNull();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(2);
  });

  it("warns before keeping a pick another source gives, and sends only offered keys", async () => {
    const overlap =
      "classes.fighter/core_traits is chosen as history proficiency, which character_origins.sage/skill_proficiencies already gives; both are kept and it counts once";
    const open = view({
      grant_choices: [
        {
          source: "classes.fighter/core_traits",
          kind: "skill",
          remaining: 1,
          options: [
            {
              key: "k-athletics",
              label: "athletics proficiency",
              schema_version: 1,
            },
            {
              key: "k-history",
              label: "history proficiency",
              overlap,
              schema_version: 1,
            },
          ],
          schema_version: 1,
        },
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet.mockResolvedValue({
      ...open,
      proposal: {
        ...PROPOSAL,
        maximum_from: 18,
        maximum_to: 18,
        current_from: 18,
        current_to: 18,
        grants: ["history proficiency from classes.fighter/core_traits chosen"],
        warnings: [overlap],
      },
    });
    renderPanel();
    fireEvent.click(await screen.findByLabelText(/history proficiency/));
    // The other option is closed: the choice takes one pick.
    expect(
      (screen.getByLabelText(/athletics proficiency/) as HTMLInputElement)
        .disabled,
    ).toBe(true);
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    expect(await screen.findByText(overlap)).toBeTruthy();
    expect(
      screen.getByText(/Both are kept and the proficiency counts once/),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      choose: ["k-history"],
      confirm: false,
    });
    // Back: nothing confirmed, so the player can pick another.
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(1);
  });

  it("repairs a recorded Primal Knowledge with an offered domain, no free text", async () => {
    const open = view({
      grant_specialize: [
        { skill: "survival", domain: "Tracking", schema_version: 1 },
        { skill: "survival", domain: "Weather signs", schema_version: 1 },
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet.mockResolvedValueOnce(open);
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Tracking (Survival)"));
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        specialization: { skill: "survival", domain: "Tracking", forgo: false },
        confirm: false,
      }),
    );
  });

  it("shows each recorded Primal Knowledge domain or forgone choice", async () => {
    const lines = [
      "Tracking chosen as a survival specialty for Primal Knowledge",
      "Primal Knowledge forgone: no new skill was left to give",
    ];
    mocks.getRpgSheet.mockResolvedValue(view({ grant_specializations: lines }));
    renderPanel();
    for (const line of lines)
      expect(await screen.findByText(line)).toBeTruthy();
  });

  it("reads back the recorded languages with their sources", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({
        languages: [
          "Common (character_creation.character_creation/-)",
          "Thieves' Cant (classes.rogue.thieves_cant/thieves_cant)",
        ],
      }),
    );
    renderPanel();
    expect(
      await screen.findByText(
        "Languages: Common (character_creation.character_creation/-); " +
          "Thieves' Cant (classes.rogue.thieves_cant/thieves_cant)",
      ),
    ).toBeTruthy();
  });

  const OPTIONS = [
    "acrobatics",
    "intimidation",
    "perception",
    "stealth",
    "survival",
  ];

  it("changes the standing hidden-check preference between checks", async () => {
    // Legacy or unset: no skill is checked, so each keeps its usual ability.
    const stored = view({ level: 3, primal_strength_options: OPTIONS });
    mocks.getRpgSheet.mockResolvedValue(stored);
    mocks.setRpgPrimalPreference.mockResolvedValueOnce({
      ...stored,
      sheet_revision: 2,
      primal_strength: ["stealth", "survival"],
    });
    renderPanel();
    const save = await screen.findByRole("button", {
      name: "Save hidden-check preference",
    });
    expect((screen.getByLabelText("Stealth") as HTMLInputElement).checked).toBe(
      false,
    );
    expect((save as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Survival"));
    fireEvent.click(screen.getByLabelText("Stealth"));
    fireEvent.click(save);
    expect((await screen.findByRole("status")).textContent).toBe(
      "Hidden-check preference saved.",
    );
    // Sent in the offered order, against the revision shown.
    expect(mocks.setRpgPrimalPreference).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      primal_strength: ["stealth", "survival"],
    });
    expect(
      (screen.getByLabelText("Survival") as HTMLInputElement).checked,
    ).toBe(true);
  });

  it("shows the server's in-flight refusal and the stored preference again", async () => {
    const stored = view({
      level: 3,
      primal_strength_options: OPTIONS,
      primal_strength: ["stealth"],
    });
    mocks.getRpgSheet.mockResolvedValue(stored);
    mocks.setRpgPrimalPreference.mockRejectedValueOnce(
      refusal(
        409,
        "turn_in_flight",
        "finish the roll or turn in progress before changing the sheet",
      ),
    );
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Stealth"));
    fireEvent.click(
      screen.getByRole("button", { name: "Save hidden-check preference" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
      "finish the roll or turn in progress",
    );
    await waitFor(() =>
      expect(
        (screen.getByLabelText("Stealth") as HTMLInputElement).checked,
      ).toBe(true),
    );
  });

  it("discards a preference draft when a refresh shows another revision", async () => {
    // Another tab saved Stealth (revision 2) while this one drafted Survival.
    const first = view({ level: 3, primal_strength_options: OPTIONS });
    const moved = { ...first, sheet_revision: 2, primal_strength: ["stealth"] };
    mocks.getRpgSheet.mockResolvedValueOnce(first).mockResolvedValue(moved);
    mocks.setRpgPrimalPreference.mockResolvedValueOnce({
      ...moved,
      sheet_revision: 3,
      primal_strength: ["stealth", "survival"],
    });
    const panel = (refreshKey: number) => (
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={refreshKey}
        disabled={false}
        onSheetChanged={vi.fn()}
      />
    );
    const { rerender } = render(panel(0));
    fireEvent.click(await screen.findByLabelText("Survival"));
    rerender(panel(1));
    const stealth = screen.getByLabelText("Stealth") as HTMLInputElement;
    await waitFor(() => expect(stealth.checked).toBe(true));
    // The stale draft is gone: the stored preference shows and nothing is
    // pending, so no save can overwrite the other tab's choice.
    expect(
      (screen.getByLabelText("Survival") as HTMLInputElement).checked,
    ).toBe(false);
    const save = screen.getByRole("button", {
      name: "Save hidden-check preference",
    }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    // A new draft starts on the shown revision and keeps the other choice.
    fireEvent.click(screen.getByLabelText("Survival"));
    fireEvent.click(save);
    await screen.findByRole("status");
    expect(mocks.setRpgPrimalPreference).toHaveBeenCalledTimes(1);
    expect(mocks.setRpgPrimalPreference).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 2,
      primal_strength: ["stealth", "survival"],
    });
  });

  it("sets the preference with the level that gains Primal Knowledge", async () => {
    const eligible = view({
      experience_points: 900,
      advancement_available: true,
      advancement_blockers: [],
      offers: [
        {
          class_record_key: "classes.barbarian",
          class_level: 3,
          die: "d12",
          fixed_allowed: true,
          rolled_by: "server",
          primal_knowledge_options: [
            { key: "survival-key", label: "Survival", schema_version: 1 },
          ],
          primal_knowledge_fallback: false,
          heroic_inspiration_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          primal_strength_options: OPTIONS,
          schema_version: 1,
        },
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValueOnce(eligible);
    renderPanel();
    fireEvent.click(
      await screen.findByLabelText("Survival", { selector: "[type=radio]" }),
    );
    fireEvent.click(screen.getByLabelText("Intimidation"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review Barbarian level 3" }),
    );
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        class_record_key: "classes.barbarian",
        method: "fixed",
        confirm: false,
        primal_knowledge: "survival-key",
        primal_strength: ["intimidation"],
      }),
    );
  });

  it("sends a correction the reduction would empty to the GameMaster, with no outcome to choose", async () => {
    const wrong = view({
      maximum_hp: 30,
      current_hp: 25,
      proposal: {
        ...PROPOSAL,
        maximum_from: 30,
        maximum_to: 8,
        current_from: 25,
        current_to: 25,
        maximum_reduction: 10,
        held: true,
      },
    });
    mocks.getRpgSheet.mockResolvedValue(wrong);
    mocks.repairRpgSheet.mockResolvedValue({
      ...wrong,
      proposal: null,
      correction_held: true,
    });
    const onSheetChanged = renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review repair" }),
    );
    expect(
      screen.getByText(/for the GameMaster to settle, not you/),
    ).toBeTruthy();
    // The only choices are to send it or go back: no outcome, no confirm.
    expect(
      screen.getAllByRole("button").map((button) => button.textContent),
    ).toEqual(["Send to the GameMaster", "Back"]);
    fireEvent.click(
      screen.getByRole("button", { name: "Send to the GameMaster" }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sent to the GameMaster. Nothing on the sheet has changed.",
    );
    expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      confirm: true,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();
    expect(screen.getByText(/waiting for the GameMaster/)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toEqual([]);
  });

  it("re-reads a sheet that changed elsewhere and replays nothing", async () => {
    mocks.getRpgSheet
      .mockResolvedValueOnce(UNEVIDENCED)
      .mockResolvedValue(view({ sheet_revision: 2, maximum_hp: 19 }));
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNEVIDENCED, proposal: PROPOSAL })
      .mockRejectedValueOnce(
        refusal(
          409,
          "sheet_revision_stale",
          "The sheet changed since you reviewed it. Nothing was saved.",
        ),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(await screen.findByLabelText("Fixed value"));
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm repair" }),
    );
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The sheet changed since you reviewed it. Nothing was saved.",
    );
    // The authoritative sheet is shown; the stale review is gone.
    await screen.findByText(/19 matches this character/);
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(2);
    expect(onSheetChanged).not.toHaveBeenCalled();
  });

  it("shows why a repair was refused and keeps the form", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    mocks.repairRpgSheet.mockRejectedValue(
      refusal(
        422,
        "validation_failed",
        "The sheet was not changed.",
        "the Constitution modifier is not established",
      ),
    );
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Fixed value"));
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The sheet was not changed. (the Constitution modifier is not established)",
    );
    expect(screen.getByRole("button", { name: "Review repair" })).toBeTruthy();
  });

  it("waits while a turn or roll is in progress", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    renderPanel(true);
    const fixed = (await screen.findByLabelText(
      "Fixed value",
    )) as HTMLInputElement;
    expect(fixed.closest("fieldset")?.disabled).toBe(true);
    const button = screen.getByRole("button", {
      name: "Review repair",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("says nothing for a story with no accepted character", async () => {
    mocks.getRpgSheet.mockRejectedValue(
      refusal(409, "setup_required", "This story has no accepted sheet yet."),
    );
    const { container } = render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalled());
    await Promise.resolve();
    expect(container.textContent).toBe("");
  });

  it("shows a sheet that cannot be read", async () => {
    mocks.getRpgSheet.mockRejectedValue(
      refusal(
        409,
        "sheet_authority_unavailable",
        "This character's Rules Package binding is not current.",
      ),
    );
    renderPanel();
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toBe(
        "This character's Rules Package binding is not current.",
      ),
    );
  });
});
