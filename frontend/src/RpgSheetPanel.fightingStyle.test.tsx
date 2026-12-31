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

// CRD Issue 15d (#231) AC2: a gained Fighting Style is chosen on the sheet
// (a feat, or Blessed Warrior with its two cantrips), never worded as a
// proficiency; a Fighter level may keep or replace its feat.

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
type Choice = NonNullable<RpgSheetView["grant_choices"]>[number];
type Offer = NonNullable<RpgSheetView["offers"]>[number];
const STYLE = "fighting_style:classes.paladin.fighting_style";
const DEFENSE = `${STYLE}:fighting_style:feat:feats.defense`;
const WARRIOR = `${STYLE}:blessed_warrior:warrior`;
const GUIDANCE = `${STYLE}:blessed_warrior:cantrip:spells.guidance`;
const FLAME = `${STYLE}:blessed_warrior:cantrip:spells.sacred_flame`;

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 2,
    experience_points: 300,
    maximum_hp: 20,
    current_hp: 20,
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

const option = (key: string, label: string) => ({
  key,
  label,
  schema_version: 1 as const,
});

const CHOICES: Choice[] = [
  {
    source: "Paladin Fighting Style",
    kind: "Fighting Style",
    remaining: 1,
    options: [
      option(DEFENSE, "Defense"),
      option(WARRIOR, "Blessed Warrior (two Cleric cantrips, below)"),
    ],
    schema_version: 1,
  },
  {
    source: "Paladin Fighting Style",
    kind: "Blessed Warrior cantrip (only with Blessed Warrior)",
    remaining: 2,
    options: [option(GUIDANCE, "Guidance"), option(FLAME, "Sacred Flame")],
    schema_version: 1,
  },
];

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

const box = (label: string) => screen.getByLabelText(label) as HTMLInputElement;

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("Fighting Style on the sheet (#231)", () => {
  it("offers the feat or Blessed Warrior, not as a proficiency, and sends the whole pick", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ grant_choices: CHOICES }));
    mocks.repairRpgSheet.mockResolvedValue(view({ grant_choices: CHOICES }));
    renderPanel();
    const legend = await screen.findByText(
      "Paladin Fighting Style: choose 1 Fighting Style",
    );
    expect(legend.tagName).toBe("LEGEND");
    expect(screen.queryByText(/proficiency/)).toBeNull();
    fireEvent.click(box("Blessed Warrior (two Cleric cantrips, below)"));
    fireEvent.click(box("Guidance"));
    fireEvent.click(box("Sacred Flame"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [WARRIOR, GUIDANCE, FLAME],
        confirm: false,
      }),
    );
  });
});

describe("Fighting Style at a Fighter level (#231)", () => {
  const offer: Offer = {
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
    fighting_style_options: ["feats.archery", "feats.great_weapon_fighting"],
    fighting_style_replacing: "feats.defense",
    schema_version: 1,
  };
  const sent = {
    expected_sheet_revision: 1,
    class_record_key: "classes.fighter",
    method: "fixed",
    confirm: false,
  };

  it("keeps the feat by default and sends a replacement only when chosen", async () => {
    const eligible = view({ advancement_available: true, offers: [offer] });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValue(eligible);
    renderPanel();
    const keep = (await screen.findByLabelText(
      "Keep Defense",
    )) as HTMLInputElement;
    expect(keep.checked).toBe(true);
    const review = () =>
      fireEvent.click(
        screen.getByRole("button", { name: "Review Fighter level 2" }),
      );
    review();
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, sent),
    );
    fireEvent.click(box("Archery"));
    review();
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, {
        ...sent,
        fighting_style: "feats.archery",
      }),
    );
  });

  it("shows an unchosen style with the level and leaves it pending by default", async () => {
    const pending = { ...offer, fighting_style_replacing: null };
    const eligible = view({ advancement_available: true, offers: [pending] });
    mocks.getRpgSheet.mockResolvedValue(eligible);
    mocks.advanceRpgSheet.mockResolvedValue(eligible);
    renderPanel();
    const later = (await screen.findByLabelText(
      "Choose later",
    )) as HTMLInputElement;
    expect(later.checked).toBe(true);
    expect(box("Archery").checked).toBe(false);
    fireEvent.click(
      screen.getByRole("button", { name: "Review Fighter level 2" }),
    );
    await waitFor(() =>
      expect(mocks.advanceRpgSheet).toHaveBeenLastCalledWith(STORY, sent),
    );
  });
});
