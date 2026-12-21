import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// CRD Issue 15d (#231): a Weapon Mastery repair choice names the weapons to
// choose, never a proficiency (Weapon Mastery grants none), while a
// proficiency choice beside it keeps its proficiency wording.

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
const ROGUE = "classes.rogue:weapon_mastery";
// As mastery_legality.choices offers them: weapon_mastery:<record>:<component>:<kind>.
const key = (kind: string) =>
  `weapon_mastery:${ROGUE}:equipment.weapons.${kind}`;
const DAGGER = key("dagger");
const RAPIER = key("rapier");
const SHORTSWORD = key("shortsword");

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 1,
    experience_points: 0,
    maximum_hp: 9,
    current_hp: 9,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: [],
    schema_version: 1,
    ...overrides,
  };
}

type Choice = NonNullable<RpgSheetView["grant_choices"]>[number];

function mastery(remaining: number): Choice {
  return {
    source: "Rogue Weapon Mastery",
    kind: "weapon mastery kind",
    remaining,
    options: [
      { key: DAGGER, label: "Dagger", schema_version: 1 },
      { key: RAPIER, label: "Rapier", schema_version: 1 },
      { key: SHORTSWORD, label: "Shortsword", schema_version: 1 },
    ],
    schema_version: 1,
  };
}

const SKILL: Choice = {
  source: "classes.rogue/core_traits",
  kind: "skill",
  remaining: 1,
  options: [
    { key: "k-stealth", label: "stealth proficiency", schema_version: 1 },
  ],
  schema_version: 1,
};

const PREVIEW = {
  maximum_from: 9,
  maximum_to: 9,
  current_from: 9,
  current_to: 9,
  maximum_reduction: 0,
  held: false,
  grants: [
    "Weapon Mastery dagger chosen at classes.rogue/weapon_mastery",
    "Weapon Mastery rapier chosen at classes.rogue/weapon_mastery",
  ],
  schema_version: 1 as const,
};

function renderPanel() {
  const onSheetChanged = vi.fn();
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSheetChanged={onSheetChanged}
    />,
  );
  return onSheetChanged;
}

const checkbox = (label: string) =>
  screen.getByLabelText(label) as HTMLInputElement;

describe("RpgSheetPanel Weapon Mastery choice (#231)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("names weapons, not a proficiency, and picks, previews and confirms two", async () => {
    const open = view({ grant_choices: [mastery(2), SKILL] });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...open, proposal: PREVIEW })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, grant_choices: [], proposal: PREVIEW }),
      );
    const onSheetChanged = renderPanel();

    const legend = await screen.findByText(
      "Rogue Weapon Mastery: choose 2 weapons",
    );
    expect(legend.tagName).toBe("LEGEND");
    expect(legend.textContent).not.toMatch(/proficiency/);
    // A proficiency choice beside it keeps its wording.
    expect(
      screen.getByText("classes.rogue/core_traits: choose 1 skill proficiency")
        .tagName,
    ).toBe("LEGEND");

    fireEvent.click(checkbox("Dagger"));
    fireEvent.click(checkbox("Rapier"));
    // The choice takes two: the third kind closes.
    expect(checkbox("Shortsword").disabled).toBe(true);
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    for (const change of PREVIEW.grants)
      expect(await screen.findByText(change)).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      choose: [DAGGER, RAPIER],
      confirm: false,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [DAGGER, RAPIER],
        confirm: true,
      }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
  });

  it("names a single weapon in the singular", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ grant_choices: [mastery(1)] }));
    renderPanel();
    expect(
      await screen.findByText("Rogue Weapon Mastery: choose 1 weapon"),
    ).toBeTruthy();
    expect(screen.queryByText(/proficiency/)).toBeNull();
  });
});
