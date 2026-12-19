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
  setRpgBaseArmorClass: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
const DEFAULT = "Default: 10 + Dexterity modifier";
const UNARMORED =
  "Barbarian Unarmored Defense: 10 + Dexterity and Constitution modifiers, without armor";
const SAVE = { name: "Save base Armor Class" };

// A Barbarian's sheet stored before the choice existed: none recorded.
function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 2,
    experience_points: 900,
    maximum_hp: 25,
    current_hp: 25,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: [],
    base_armor_class_options: ["default", "unarmored_defense"],
    base_armor_class: null,
    schema_version: 1,
    ...overrides,
  };
}

function renderPanel(refreshKey = 0) {
  return render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={refreshKey}
      disabled={false}
      onSheetChanged={vi.fn()}
    />,
  );
}

function radio(label: string): HTMLInputElement {
  return screen.getByLabelText(label) as HTMLInputElement;
}

describe("the base Armor Class choice (Only One Base AC)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("records the lower default on a legacy sheet, then changes it", async () => {
    mocks.getRpgSheet.mockResolvedValue(view());
    mocks.setRpgBaseArmorClass
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, base_armor_class: "default" }),
      )
      .mockResolvedValueOnce(
        view({ sheet_revision: 3, base_armor_class: "unarmored_defense" }),
      );
    renderPanel();
    expect(await screen.findByText(/\(not chosen yet\)/)).toBeTruthy();
    const save = screen.getByRole("button", SAVE) as HTMLButtonElement;
    // Nothing is chosen for the player: neither is checked, nothing to save.
    expect(radio(DEFAULT).checked || radio(UNARMORED).checked).toBe(false);
    expect(save.disabled).toBe(true);
    fireEvent.click(radio(DEFAULT));
    fireEvent.click(save);
    expect((await screen.findByRole("status")).textContent).toBe(
      "Base Armor Class saved.",
    );
    expect(mocks.setRpgBaseArmorClass).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      base_armor_class: "default",
    });
    expect(radio(DEFAULT).checked).toBe(true);
    expect(screen.queryByText(/\(not chosen yet\)/)).toBeNull();
    // Changed later, against the revision now shown.
    fireEvent.click(radio(UNARMORED));
    fireEvent.click(screen.getByRole("button", SAVE));
    await waitFor(() => expect(radio(UNARMORED).checked).toBe(true));
    expect(mocks.setRpgBaseArmorClass).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 2,
      base_armor_class: "unarmored_defense",
    });
  });

  it("shows the server's in-flight refusal and the stored choice again", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({ base_armor_class: "unarmored_defense" }),
    );
    mocks.setRpgBaseArmorClass.mockRejectedValueOnce(
      new ApiRequestError(409, {
        error_code: "turn_in_flight" as never,
        message:
          "finish the roll or turn in progress before changing the sheet",
        detail: null,
        schema_version: 1,
      }),
    );
    renderPanel();
    await screen.findByRole("button", SAVE);
    fireEvent.click(radio(DEFAULT));
    fireEvent.click(screen.getByRole("button", SAVE));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "finish the roll or turn in progress",
    );
    await waitFor(() => expect(radio(UNARMORED).checked).toBe(true));
  });

  it("discards a draft when a refresh shows another revision", async () => {
    const moved = view({ sheet_revision: 2, base_armor_class: "default" });
    mocks.getRpgSheet.mockResolvedValueOnce(view()).mockResolvedValue(moved);
    const { rerender } = renderPanel(0);
    fireEvent.click(await screen.findByLabelText(UNARMORED));
    rerender(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={1}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    await waitFor(() => expect(radio(DEFAULT).checked).toBe(true));
    expect(
      (screen.getByRole("button", SAVE) as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(mocks.setRpgBaseArmorClass).not.toHaveBeenCalled();
  });

  it("is disabled while a correction is held, the choice still shown", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({ base_armor_class: "default", correction_held: true }),
    );
    renderPanel();
    const shown = (await screen.findByLabelText(DEFAULT)) as HTMLInputElement;
    expect(shown.checked).toBe(true);
    expect(shown.disabled && radio(UNARMORED).disabled).toBe(true);
  });

  it("offers nothing when the sheet has no other base Armor Class", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ base_armor_class_options: [] }));
    renderPanel();
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalled());
    await screen.findAllByText(/./);
    expect(screen.queryByRole("button", SAVE)).toBeNull();
    expect(screen.queryByLabelText(DEFAULT)).toBeNull();
  });
});
