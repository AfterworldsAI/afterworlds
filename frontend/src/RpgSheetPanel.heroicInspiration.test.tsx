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

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  setRpgHeroicInspirationPreference: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
const PREF = /reroll a natural 1 on a hidden D20/;

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 2,
    level: 3,
    experience_points: 900,
    maximum_hp: 20,
    current_hp: 20,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    advancement_available: false,
    advancement_blockers: [],
    heroic_inspiration: true,
    heroic_inspiration_hidden_reroll: null,
    heroic_inspiration_preference_offered: true,
    schema_version: 1,
    ...overrides,
  };
}

function renderPanel() {
  return render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSheetChanged={vi.fn()}
    />,
  );
}

describe("Heroic Inspiration on the player's sheet", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("shows it held and saves the offered preference, default unset", async () => {
    mocks.getRpgSheet.mockResolvedValue(view());
    mocks.setRpgHeroicInspirationPreference
      .mockResolvedValueOnce(
        view({
          sheet_revision: 3,
          heroic_inspiration_hidden_reroll: "reroll_natural_1",
        }),
      )
      .mockResolvedValueOnce(view({ sheet_revision: 4 }));
    renderPanel();
    expect((await screen.findByText(/Heroic Inspiration: /)).textContent).toBe(
      "Heroic Inspiration: held",
    );
    const box = screen.getByLabelText(PREF) as HTMLInputElement;
    // Nothing is set for the player: it starts saved.
    expect(box.checked).toBe(false);
    fireEvent.click(box);
    await waitFor(() => expect(box.checked).toBe(true));
    expect(mocks.setRpgHeroicInspirationPreference).toHaveBeenLastCalledWith(
      STORY,
      {
        expected_sheet_revision: 2,
        heroic_inspiration_hidden_reroll: "reroll_natural_1",
      },
    );
    // Unset again, against the revision now shown.
    fireEvent.click(box);
    await waitFor(() => expect(box.checked).toBe(false));
    expect(mocks.setRpgHeroicInspirationPreference).toHaveBeenLastCalledWith(
      STORY,
      { expected_sheet_revision: 3, heroic_inspiration_hidden_reroll: null },
    );
  });

  it("shows it spent, the stored choice kept", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({
        heroic_inspiration: false,
        heroic_inspiration_hidden_reroll: "reroll_natural_1",
      }),
    );
    renderPanel();
    expect((await screen.findByText(/Heroic Inspiration: /)).textContent).toBe(
      "Heroic Inspiration: not held",
    );
    expect((screen.getByLabelText(PREF) as HTMLInputElement).checked).toBe(
      true,
    );
  });

  it("offers no preference where the sheet does not", async () => {
    mocks.getRpgSheet.mockResolvedValue(
      view({
        heroic_inspiration: false,
        heroic_inspiration_preference_offered: false,
      }),
    );
    renderPanel();
    await screen.findByText(/Heroic Inspiration: not held/);
    expect(screen.queryByLabelText(PREF)).toBeNull();
  });

  it("is disabled while a correction is held", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ correction_held: true }));
    renderPanel();
    const box = (await screen.findByLabelText(PREF)) as HTMLInputElement;
    expect(box.disabled).toBe(true);
  });
});
