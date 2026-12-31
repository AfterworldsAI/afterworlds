import { describe, expect, it } from "vitest";

import type { SceneView } from "./api/client";
import scene from "./fixtures/millYardScene.json";
import cave from "./fixtures/sunkenCaveScene.json";
import {
  asSnapshot,
  chooseSide,
  doorSquares,
  extendLegs,
  extendRoute,
  feetInTheAir,
  footingsAt,
  heightNotes,
  highestAt,
  label,
  moverSquare,
  needsHeights,
  overhead,
  parseLabel,
  pathOf,
  sketch,
  stepAllowed,
  sunRuns,
  tokenHeight,
  traceRoute,
} from "./mapModel";
import type { Leg, MapSnapshot, MapToken, Square } from "./mapModel";

const view = scene as unknown as SceneView;
const snap = asSnapshot(view.snapshot);
const allowance = view.allowance!;
const B5: Square = [1, 4];

describe("mapModel (issue #211)", () => {
  it("labels squares the way the server does", () => {
    expect(label([0, 0])).toBe("A1");
    expect(label([7, 4])).toBe("H5");
    expect(label([26, 9])).toBe("AA10");
    expect(parseLabel("AA10")).toEqual([26, 9]);
    expect(parseLabel("H5")).toEqual([7, 4]);
    expect(parseLabel("not")).toBeNull();
  });

  it("finds the mover's square from the allowance", () => {
    expect(moverSquare(snap, allowance)).toEqual(B5);
    expect(moverSquare(snap, null)).toBeNull();
  });

  it("a far tap fills the route the server priced", () => {
    const route = traceRoute(allowance, B5, [7, 4])!;
    expect(route.map(label)).toEqual([
      "B5",
      "C5",
      "D5",
      "E5",
      "F5",
      "G5",
      "H5",
    ]);
    expect(traceRoute(allowance, B5, [20, 20])).toBeNull();
  });

  it("keeps the server's route even where the costs suggest another", () => {
    // Codex round 9: a cheaper-looking way can need Dash or a second door,
    // so the far tap never rebuilds the route from costs.
    const detour = { ...allowance, routes: { ...allowance.routes } };
    detour.routes["E5"] = ["B5", "B6", "C7", "D7", "E6", "E5"];
    const route = traceRoute(detour, B5, [4, 4])!;
    expect(route.map(label)).toEqual(["B5", "B6", "C7", "D7", "E6", "E5"]);
    expect(extendRoute(snap, detour, [B5], [4, 4]).map(label)).toEqual(
      route.map(label),
    );
    // A route that doesn't start at the mover is not used.
    detour.routes["E5"] = ["C5", "D5", "E5"];
    expect(traceRoute(detour, B5, [4, 4])).toBeNull();
  });

  it("taps add a step, cut the route back, or fill to a far square", () => {
    let route: Square[] = [B5];
    route = extendRoute(snap, allowance, route, [2, 3]);
    expect(route.map(label)).toEqual(["B5", "C4"]);
    route = extendRoute(snap, allowance, route, [4, 2]);
    expect(route[route.length - 1]).toEqual([4, 2]);
    expect(route[0]).toEqual(B5);
    route = extendRoute(snap, allowance, route, [2, 3]);
    expect(route.map(label)).toEqual(["B5", "C4"]);
  });

  it("the garden wall blocks a drawn step but the line of a door does not", () => {
    // Wall on the line between B8 and C8.
    expect(stepAllowed(snap, [1, 7], [2, 7])).toBe(false);
    expect(stepAllowed(snap, [1, 6], [2, 6])).toBe(true);
    // The mill door's line between H5 and I5.
    expect(stepAllowed(snap, [7, 4], [8, 4])).toBe(true);
    expect(stepAllowed(snap, [1, 4], [3, 4])).toBe(false);
  });

  it("puts in words what the story told of a place with no squares yet", () => {
    // A real Branching scene (issue #211 M4): two rooms the narration named,
    // never drawn, so nothing on the graph paper but their outlines.
    const coarse = asSnapshot((cave as unknown as SceneView).snapshot);
    expect(coarse.terrain.join("").trim()).toBe("");
    expect(sketch(coarse)).toEqual([
      {
        areaId: "cave-floor",
        label: "cave floor",
        lines: [
          "You are here",
          "high ledge: ledge, 15 ft up along the east wall",
          "sinkhole: a pit 10 ft across, 20 ft deep",
          "rope, beside high ledge",
          "On to cave mouth",
        ],
      },
      {
        areaId: "cave-mouth",
        label: "cave mouth",
        lines: ["On to cave floor"],
      },
    ]);
    // On a partly drawn map, only the room still sketched is put in words.
    expect(sketch(snap)).toEqual([
      {
        areaId: "mill",
        label: "the mill",
        lines: ["On to the yard through mill door, closed"],
      },
    ]);
  });
});

describe("sunRuns", () => {
  it("is empty for a map the story marked no sun or shade on", () => {
    expect(snap.sun).toEqual([]);
    expect(sunRuns(snap)).toEqual([]);
  });

  it("reads each row's marks as runs, ignoring unmarked squares", () => {
    const marked = asSnapshot({
      ...view.snapshot,
      sun: ["ss h", " hhs"],
    });
    expect(sunRuns(marked)).toEqual([
      { mark: "sunlit", col: 0, row: 0, length: 2 },
      { mark: "shade", col: 3, row: 0, length: 1 },
      { mark: "shade", col: 1, row: 1, length: 2 },
      { mark: "sunlit", col: 3, row: 1, length: 1 },
    ]);
  });
});

describe("heights on the map (issue #211, flight)", () => {
  const FLAT: MapSnapshot = asSnapshot({
    width: 12,
    height: 12,
    terrain: Array.from({ length: 12 }, () => ".".repeat(12)),
  });
  const sq = (text: string) => parseLabel(text) as Square;
  const gallery = {
    level_id: "gallery",
    kind: "balcony",
    label: "gallery",
    squares: [sq("C1"), sq("D1")],
    height_ft: 10,
    underside_ft: 9,
  };
  const withGallery: MapSnapshot = { ...FLAT, levels: [gallery] };
  const said = (path: { square: Square; z: number }[]) =>
    path.map((p) => `${label(p.square)}@${p.z}`).join(" ");

  it("climbs 5 ft a square, then flies level (the shared F12 example)", () => {
    const legs = [{ squares: ["H9", "H10", "H11"].map(sq), flyAt: 15 }];
    expect(said(pathOf(FLAT, sq("H8"), 0, legs))).toBe(
      "H8@0 H9@5 H10@10 H11@15",
    );
  });

  it("finishes a climb or a landing straight up or down", () => {
    expect(said(pathOf(FLAT, sq("A1"), 0, [{ squares: [], flyAt: 10 }]))).toBe(
      "A1@0 A1@5 A1@10",
    );
    const lands = [
      { squares: [sq("B1")], flyAt: 10 },
      { squares: [sq("C1")], flyAt: 3 },
    ];
    expect(said(pathOf(FLAT, sq("A1"), 0, lands))).toBe(
      "A1@0 B1@5 B1@10 C1@5 C1@3",
    );
  });

  it("walks beneath a balcony, or on top of it when chosen", () => {
    const squares = ["B1", "C1"].map(sq);
    const under = pathOf(withGallery, sq("A1"), 0, [{ squares, flyAt: null }]);
    expect(said(under)).toBe("A1@0 B1@0 C1@0");
    expect(needsHeights(withGallery, under)).toBe(false);
    const over = pathOf(withGallery, sq("A1"), 0, [
      { squares, flyAt: null, onTop: true },
    ]);
    expect(said(over)).toBe("A1@0 B1@0 C1@10");
    expect(needsHeights(withGallery, over)).toBe(true);
  });

  it("walks a bridge across a pit, and jumps a pit beneath a balcony", () => {
    const pit = { pit_id: "p", squares: [sq("C1"), sq("D1")], depth_ft: 20 };
    const walk = (height_ft: number, z: number, onTop?: boolean) => {
      const levels = [{ ...gallery, height_ft, underside_ft: height_ft - 1 }];
      const chasm: MapSnapshot = { ...FLAT, levels, pits: [pit] };
      const squares = ["C1", "D1"].map(sq);
      const path = pathOf(chasm, sq("B1"), z, [
        { squares, flyAt: null, ...(onTop === undefined ? {} : { onTop }) },
      ]);
      return said(path);
    };
    expect(walk(10, 10)).toBe("B1@10 C1@10 D1@10");
    expect(walk(2, 0)).toBe("B1@0 C1@2 D1@2");
    expect(walk(10, 0)).toBe("B1@0 C1@0 D1@0");
    expect(walk(10, 0, true)).toBe("B1@0 C1@10 D1@10");
    expect(walk(10, 0, false)).toBe("B1@0 C1@0 D1@0");
  });

  it("changes only the squares not yet chosen when a side is chosen", () => {
    const wide: MapSnapshot = {
      ...FLAT,
      levels: [{ ...gallery, squares: ["B1", "C1", "D1"].map(sq) }],
    };
    const heights = (from: number, legs: Leg[]) =>
      pathOf(wide, sq("A1"), from, legs)
        .map((p) => p.z)
        .join(" ");
    const more = (legs: Leg[], ...labels: string[]): Leg[] => {
      const last = legs[legs.length - 1]!;
      const squares = [...last.squares, ...labels.map(sq)];
      return [...legs.slice(0, -1), { ...last, squares }];
    };
    const side = (from: number, legs: Leg[], onTop: boolean) =>
      chooseSide(wide, sq("A1"), from, legs, onTop);
    // Nothing chosen yet: the whole line goes up, and comes back down.
    const drawn: Leg[] = [{ squares: ["B1", "C1", "D1"].map(sq), flyAt: null }];
    const up = side(0, drawn, true);
    expect(heights(0, up)).toBe("0 10 10 10");
    expect(heights(0, side(0, up, false))).toBe("0 0 0 0");
    // Chosen at B1 and drawn on: only the end changes.
    const first: Leg[] = [{ squares: [sq("B1")], flyAt: null }];
    const on = more(side(0, first, true), "C1", "D1");
    const under = side(0, on, false);
    expect(heights(0, under)).toBe("0 10 10 0");
    expect(heights(0, side(0, under, true))).toBe("0 10 10 10");
    const allowance = { ...view.allowance!, routes: {} };
    const cut = extendLegs(wide, allowance, sq("A1"), on, sq("B1"));
    // Cut back to where it was chosen, the choice is that square's again.
    expect(heights(0, side(0, cut, false))).toBe("0 0");
    // A walk that is on top without choosing it stays there till the end.
    expect(heights(10, side(10, drawn, false))).toBe("10 10 10 0");
  });

  it("draws no step on foot through the wall above a door", () => {
    const edge = { orient: "v" as const, col: 1, row: 0 };
    const door = { feature_id: "d", kind: "door", squares: [], edge };
    const at = (height_ft?: number, top_ft?: number): MapSnapshot => ({
      ...FLAT,
      vwalls: Array.from({ length: 12 }, () => " |" + " ".repeat(11)),
      features: [height_ft === undefined ? door : { ...door, height_ft }],
      ...(top_ft === undefined ? {} : { wall_tops: [{ edge, top_ft }] }),
    });
    expect(stepAllowed(at(), sq("A1"), sq("B1"), 0)).toBe(true);
    expect(stepAllowed(at(), sq("A1"), sq("B1"), 10)).toBe(false);
    expect(stepAllowed(at(15), sq("A1"), sq("B1"), 10)).toBe(true);
    expect(stepAllowed(at(7, 8), sq("A1"), sq("B1"), 10)).toBe(true);
  });

  it("doesn't walk beneath what is too low (Codex review of PR 267)", () => {
    const [gallery] = withGallery.levels;
    const low: MapSnapshot = {
      ...withGallery,
      levels: [{ ...gallery!, height_ft: 5, underside_ft: 4 }],
    };
    const squares = [sq("C1")];
    for (const onTop of [undefined, true, false]) {
      const path = pathOf(low, sq("B1"), 0, [{ squares, flyAt: null, onTop }]);
      expect(said(path)).toBe("B1@0 C1@5");
      expect(needsHeights(low, path)).toBe(false);
    }
    expect(footingsAt(low, sq("C1"))).toEqual([5]);
    expect(footingsAt(withGallery, sq("C1"))).toEqual([0, 10]);
    // On top only with the height for it beneath the ceiling.
    const [area] = snap.areas;
    const indoors = (ceiling_ft: number): MapSnapshot => ({
      ...withGallery,
      areas: [{ ...area!, bounds: [0, 0, 20, 20], ceiling_ft }],
    });
    expect(footingsAt(indoors(12), sq("C1"))).toEqual([0]);
    expect(footingsAt(indoors(15), sq("C1"))).toEqual([0, 10]);
    // 9 ft is room for a person and not for an ogre.
    expect(footingsAt(withGallery, sq("C1"), 2)).toEqual([10]);
  });

  it("stands a wide creature on the highest of its squares", () => {
    const { underside_ft, ...solid } = withGallery.levels[0]!;
    expect(underside_ft).toBeDefined();
    const step: MapSnapshot = {
      ...FLAT,
      levels: [{ ...solid, squares: [sq("B1")], height_ft: 5 }],
    };
    const ogre: MapToken = {
      token_id: "o",
      glyph: "o",
      side: "neutral",
      square: sq("A1"),
      footprint: 2,
    };
    expect(tokenHeight(step, ogre)).toBe(5);
    expect(feetInTheAir(step, ogre)).toBe(0);
    expect(feetInTheAir(step, { ...ogre, z_ft: 15 })).toBe(10);
    expect(needsHeights(step, [{ square: sq("A1"), z: 5 }], 2)).toBe(false);
  });

  it("knows who is in the air and who is beneath", () => {
    const token = (square: string, z_ft?: number): MapToken => ({
      token_id: "t",
      glyph: "t",
      side: "neutral",
      square: sq(square),
      ...(z_ft === undefined ? {} : { z_ft }),
    });
    expect(feetInTheAir(withGallery, token("A1", 15))).toBe(15);
    expect(feetInTheAir(withGallery, token("C1", 15))).toBe(5);
    expect(feetInTheAir(withGallery, token("C1"))).toBe(0);
    expect(tokenHeight(withGallery, token("C1"))).toBe(10);
    expect(overhead(withGallery, token("C1", 0))?.level_id).toBe("gallery");
    expect(overhead(withGallery, token("C1"))).toBeNull();
  });

  it("flies straight to a far tap and cuts back to a tapped square", () => {
    const allowance = {
      token_id: "t",
      speed_ft: 0,
      dash_ft: 0,
      costs: {},
      warnings: {},
      routes: {},
      judged: true,
      flying: true,
      schema_version: 1,
    } as const;
    const start = [{ squares: [], flyAt: 10 }];
    const there = extendLegs(FLAT, allowance, sq("A1"), start, sq("D2"));
    expect(there[0]?.squares.map(label)).toEqual(["B2", "C2", "D2"]);
    const back = extendLegs(FLAT, allowance, sq("A1"), there, sq("B2"));
    expect(back[0]?.squares.map(label)).toEqual(["B2"]);
  });

  it("goes the way the map offers round what is in the air's way", () => {
    // The offered way, once: a line drawn on from there goes straight.
    const allowance = {
      ...JUDGED,
      routes: { C2: ["A2", "A3", "B3", "C3", "C2"] },
    };
    const still = [{ squares: [], flyAt: 10 }];
    const go = (legs: Leg[], to: string) =>
      extendLegs(FLAT, allowance, sq("A2"), legs, sq(to), 10)
        .flatMap((l) => l.squares)
        .map(label);
    expect(go(still, "C2")).toEqual(["A3", "B3", "C3", "C2"]);
    expect(go(still, "C3")).toEqual(["B3", "C3"]);
    const higher = [{ squares: [], flyAt: 15 }];
    expect(go(higher, "C2")).toEqual(["B2", "C2"]);
  });

  const JUDGED = {
    token_id: "t",
    speed_ft: 0,
    dash_ft: 0,
    costs: {},
    warnings: {},
    routes: {},
    judged: true,
    flying: true,
    schema_version: 1,
  } as const;

  it("keeps a flight and its landing when the walk on goes far", () => {
    const legs: Leg[] = [
      { squares: [sq("B1")], flyAt: 5 },
      { squares: [], flyAt: 0 },
      { squares: [], flyAt: null },
    ];
    // The server prices routes from where the move starts, not from here.
    const routes = { D3: ["A1", "A2", "B3", "C3", "D3"] };
    const on = extendLegs(
      FLAT,
      { ...JUDGED, routes },
      sq("A1"),
      legs,
      sq("D3"),
    );
    expect(said(pathOf(FLAT, sq("A1"), 0, on))).toBe(
      "A1@0 B1@5 B1@0 C2@0 D3@0",
    );
    // With no straight way on, nothing drawn is lost.
    const wall = {
      ...FLAT,
      vwalls: Array.from({ length: 12 }, () => "  |" + " ".repeat(10)),
    };
    expect(
      extendLegs(wall, { ...JUDGED, routes }, sq("A1"), legs, sq("D3")),
    ).toEqual(legs);
  });

  it("cuts back to a landing with the landing kept", () => {
    const legs: Leg[] = [
      { squares: [sq("B1"), sq("C1")], flyAt: 10 },
      { squares: [], flyAt: 0 },
      { squares: [sq("D1")], flyAt: null },
    ];
    const cut = (to: string) =>
      said(
        pathOf(
          FLAT,
          sq("A1"),
          0,
          extendLegs(FLAT, JUDGED, sq("A1"), legs, sq(to)),
        ),
      );
    expect(cut("C1")).toBe("A1@0 B1@5 C1@10 C1@5 C1@0");
    expect(cut("B1")).toBe("A1@0 B1@5 B1@10");
  });

  it("chooses a side of this balcony, not of one passed before it", () => {
    const two: MapSnapshot = {
      ...FLAT,
      levels: [
        { ...gallery, squares: [sq("B1")] },
        { ...gallery, level_id: "loft", squares: [sq("D1"), sq("E1")] },
      ],
    };
    const squares = ["B1", "C1", "D1", "E1"].map(sq);
    const up = chooseSide(two, sq("A1"), 0, [{ squares, flyAt: null }], true);
    expect(said(pathOf(two, sq("A1"), 0, up))).toBe(
      "A1@0 B1@0 C1@0 D1@10 E1@10",
    );
  });

  it("knows how high someone gets under what is overhead", () => {
    const [area] = snap.areas;
    const room: MapSnapshot = {
      ...withGallery,
      areas: [{ ...area!, bounds: [0, 0, 20, 20], ceiling_ft: 30 }],
    };
    expect(highestAt(room, sq("A1"), 0)).toBe(25);
    expect(highestAt(room, sq("C1"), 0)).toBe(4);
    expect(highestAt(room, sq("C1"), 10)).toBe(25);
    expect(highestAt(withGallery, sq("A1"), 0)).toBe(Infinity);
  });

  it("goes over no wall above a gate taller than its wall", () => {
    const edge = { orient: "v" as const, col: 1, row: 0 };
    const gate: MapSnapshot = {
      ...FLAT,
      vwalls: Array.from({ length: 12 }, () => " |" + " ".repeat(11)),
      features: [{ feature_id: "g", kind: "door", squares: [], edge }],
      wall_tops: [{ edge, top_ft: 5 }],
    };
    expect(stepAllowed(gate, sq("A1"), sq("B1"), 3)).toBe(true);
    // Down off a deck, the door is beneath it.
    const wall: MapSnapshot = { ...gate, wall_tops: [] };
    expect(stepAllowed(wall, sq("A1"), sq("B1"), 0, 10)).toBe(false);
    expect(stepAllowed(wall, sq("A1"), sq("B1"), 0, 5)).toBe(true);
  });

  it("draws a wide door across each of its squares", () => {
    const gate = {
      feature_id: "gate",
      kind: "door",
      squares: [],
      edge: { orient: "v" as const, col: 1, row: 0 },
      width_ft: 10,
      height_ft: 12,
    };
    const snap: MapSnapshot = {
      ...FLAT,
      vwalls: Array.from({ length: 12 }, () => " |" + " ".repeat(11)),
      features: [gate],
    };
    expect(doorSquares(gate)).toBe(2);
    expect(stepAllowed(snap, sq("A1"), sq("B1"))).toBe(true);
    expect(stepAllowed(snap, sq("A2"), sq("B2"))).toBe(true);
    expect(stepAllowed(snap, sq("A3"), sq("B3"))).toBe(false);
    expect(heightNotes({ ...snap, levels: [gallery] })).toEqual([
      "gallery: 10 ft up, 9 ft of space beneath",
      "gate, 10 ft wide and 12 ft high",
    ]);
  });
});
