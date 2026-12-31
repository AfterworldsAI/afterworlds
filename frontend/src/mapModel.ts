/**
 * Issue #211 (mapper M1): what the map view reads from the player view, and
 * the route-drawing helpers. Display only: nothing here decides a move. The
 * server walks every route again and refuses what it won't accept.
 */
import type { SceneAllowance } from "./api/client";

export type Square = [number, number];

export interface MapEdge {
  orient: "h" | "v";
  col: number;
  row: number;
}

export interface MapFeature {
  feature_id: string;
  kind: string;
  label?: string;
  squares: Square[];
  edge: MapEdge | null;
  state?: string | null;
  blocks_step?: boolean;
  /** A door's opening, where the story sized it. */
  width_ft?: number;
  height_ft?: number;
  /** The underside of something held up off the floor, or a door's sill. */
  bottom_ft?: number;
  /** The top of a thing that can't be stepped through. */
  top_ft?: number | "full";
}

export interface MapPit {
  pit_id: string;
  squares: Square[];
  depth_ft: number;
  label?: string;
  area_id?: string | null;
  width_ft?: number;
}

export interface MapLevel {
  level_id: string;
  squares: Square[];
  height_ft: number;
  kind: string;
  label?: string;
  area_id?: string | null;
  along?: string | null;
  /** How high the open space beneath it is; left out for a solid one. */
  underside_ft?: number;
}

export interface MapRelation {
  subject: string;
  relation: string;
  object: string;
  via?: string | null;
}

export interface MapZone {
  zone_id: string;
  label: string;
  area_id: string;
}

export interface MapPlacement {
  token_id: string;
  zone_id: string;
  text?: string;
  height_ft?: number;
}

export interface MapCoarse {
  zones: MapZone[];
  relations: MapRelation[];
  placements: MapPlacement[];
}

export interface MapToken {
  token_id: string;
  glyph: string;
  side: "party" | "hostile" | "neutral";
  label?: string;
  square: Square | null;
  footprint?: number;
  /** How high it is, when it isn't on its square's top surface: in the air,
   * or on the floor beneath a balcony. */
  z_ft?: number;
}

export interface MapArea {
  area_id: string;
  label: string;
  level: "coarse" | "gridded";
  setting: "worked" | "natural";
  indoors: boolean;
  bounds: [number, number, number, number];
  ceiling_ft?: number;
  open_above?: boolean;
}

export interface MapWallTop {
  edge: MapEdge;
  top_ft: number | "full";
}

export interface MapSnapshot {
  width: number;
  height: number;
  terrain: string[];
  hwalls: string[];
  vwalls: string[];
  areas: MapArea[];
  /** How high the walls the story sized reach. */
  wall_tops?: MapWallTop[];
  features: MapFeature[];
  pits: MapPit[];
  levels: MapLevel[];
  tokens: MapToken[];
  coarse: MapCoarse;
  /** Sun and shade the story established, one character a square: "s"
   * sunlit, "h" shade, space unmarked. Empty when none is marked. */
  sun: string[];
}

/** The player view's snapshot, typed for drawing. */
export function asSnapshot(raw: { [key: string]: unknown }): MapSnapshot {
  const s = raw as Partial<MapSnapshot>;
  return {
    width: s.width ?? 0,
    height: s.height ?? 0,
    terrain: s.terrain ?? [],
    hwalls: s.hwalls ?? [],
    vwalls: s.vwalls ?? [],
    areas: s.areas ?? [],
    wall_tops: s.wall_tops ?? [],
    features: s.features ?? [],
    pits: s.pits ?? [],
    levels: s.levels ?? [],
    tokens: s.tokens ?? [],
    coarse: {
      zones: s.coarse?.zones ?? [],
      relations: s.coarse?.relations ?? [],
      placements: s.coarse?.placements ?? [],
    },
    sun: s.sun ?? [],
  };
}

export type SunMark = "sunlit" | "shade";

/** A run of squares along one row with the same sun or shade mark. */
export interface SunRun {
  mark: SunMark;
  col: number;
  row: number;
  length: number;
}

const SUN_MARKS: Record<string, SunMark> = { s: "sunlit", h: "shade" };

/** The story's sun and shade as runs along each row, for drawing a few
 * shapes instead of one per square. Only what the player view carries: a
 * square the party doesn't know has no mark here. */
export function sunRuns(snap: MapSnapshot): SunRun[] {
  const runs: SunRun[] = [];
  snap.sun.forEach((line, row) => {
    let col = 0;
    while (col < line.length) {
      const mark = SUN_MARKS[line[col] ?? " "];
      if (mark === undefined) {
        col++;
        continue;
      }
      let end = col + 1;
      while (end < line.length && line[end] === line[col]) end++;
      runs.push({ mark, col, row, length: end - col });
      col = end;
    }
  });
  return runs;
}

/** One area the story has only described, with what it holds. */
export interface SketchArea {
  areaId: string;
  label: string;
  lines: string[];
}

/** The ceiling the story settled, or nothing while it is unknown. */
function above(a: MapArea): string {
  if (a.ceiling_ft !== undefined) return `The ceiling is ${a.ceiling_ft} ft up`;
  return a.open_above ? "Open to the sky" : "";
}

function beneath(lv: MapLevel): string {
  return lv.underside_ft !== undefined
    ? `, ${lv.underside_ft} ft of space beneath`
    : "";
}

/** A door's size, where the story gave one. */
function opening(f: MapFeature): string {
  if (f.width_ft === undefined && f.height_ft === undefined) return "";
  const wide = f.width_ft ?? DOOR_WIDTH_FT;
  return `, ${wide} ft wide and ${f.height_ft ?? DOOR_HEIGHT_FT} ft high`;
}

/** A door the story doesn't size (the Owner's pick, Dec 30). */
const DOOR_WIDTH_FT = 5;
const DOOR_HEIGHT_FT = 7;

/** What the map holds of how high things are, in words: what the paper
 * can't show, for the areas that are drawn. */
export function heightNotes(snap: MapSnapshot): string[] {
  const out: string[] = [];
  for (const a of snap.areas) {
    const over = above(a);
    if (a.level === "gridded" && over !== "") out.push(`${a.label}: ${over}`);
  }
  for (const lv of snap.levels) {
    if (lv.squares.length === 0) continue;
    out.push(`${lv.label || lv.level_id}: ${lv.height_ft} ft up${beneath(lv)}`);
  }
  for (const f of snap.features) {
    const name = f.label || f.feature_id;
    if (f.edge !== null) {
      const size = opening(f);
      if (size !== "") out.push(`${name}${size}`);
    } else if (f.squares.length > 0 && f.bottom_ft !== undefined) {
      out.push(`${name}: overhead, ${f.bottom_ft} ft up`);
    }
  }
  return out;
}

/** What the story has told of each area that has no squares yet (issue #211
 * M4), in words: a Branching story never draws a move, so its rooms may stay
 * sketched, and the map still shows what the party knows of them. Built from
 * the player view only. */
export function sketch(snap: MapSnapshot): SketchArea[] {
  const names = new Map<string, string>();
  for (const a of snap.areas) names.set(a.area_id, a.label);
  for (const f of snap.features)
    names.set(f.feature_id, f.label || f.feature_id);
  for (const lv of snap.levels) names.set(lv.level_id, lv.label || lv.level_id);
  for (const p of snap.pits) names.set(p.pit_id, p.label || p.pit_id);
  for (const t of snap.tokens) names.set(t.token_id, t.label || t.token_id);
  const name = (id: string) => names.get(id) ?? id;
  const zoneArea = new Map(
    snap.coarse.zones.map((z) => [z.zone_id, z.area_id]),
  );
  const rels = snap.coarse.relations;
  const near = (id: string) =>
    rels
      .filter(
        (r) =>
          r.subject === id &&
          (r.relation === "beside" || r.relation === "near"),
      )
      .map((r) => `, ${r.relation} ${name(r.object)}`)
      .join("");
  const inside = (id: string, areaId: string) =>
    rels.some(
      (r) => r.subject === id && r.relation === "inside" && r.object === areaId,
    );

  return snap.areas
    .filter((a) => a.level === "coarse")
    .map((a) => {
      const lines: string[] = [];
      const over = above(a);
      if (over !== "") lines.push(over);
      for (const t of snap.tokens) {
        if (t.square !== null) continue;
        const placed = snap.coarse.placements.find(
          (p) => p.token_id === t.token_id,
        );
        const here = placed
          ? zoneArea.get(placed.zone_id) === a.area_id
          : inside(t.token_id, a.area_id);
        if (!here) continue;
        const who = name(t.token_id);
        const is = who === "You" ? "You are" : `${who} is`;
        const up = placed?.height_ft
          ? `, ${placed.height_ft} ft up in the air`
          : "";
        lines.push(`${is} here${up}${near(t.token_id)}`);
      }
      for (const lv of snap.levels) {
        if (lv.squares.length > 0 || lv.area_id !== a.area_id) continue;
        const wall = lv.along ? ` along the ${lv.along} wall` : "";
        lines.push(
          `${name(lv.level_id)}: ${lv.kind}, ${lv.height_ft} ft up${wall}` +
            beneath(lv),
        );
      }
      for (const p of snap.pits) {
        if (p.squares.length > 0 || p.area_id !== a.area_id) continue;
        lines.push(
          `${name(p.pit_id)}: a pit ${p.width_ft ?? 10} ft across,` +
            ` ${p.depth_ft} ft deep`,
        );
      }
      for (const f of snap.features) {
        if (f.squares.length > 0 || f.edge !== null) continue;
        if (!inside(f.feature_id, a.area_id)) continue;
        const state = f.state ? ` (${f.state})` : "";
        lines.push(`${name(f.feature_id)}${state}${near(f.feature_id)}`);
      }
      for (const r of rels) {
        if (r.relation !== "adjacent" && r.relation !== "joined_by") continue;
        const other =
          r.subject === a.area_id
            ? r.object
            : r.object === a.area_id
              ? r.subject
              : null;
        if (other === null) continue;
        const via = r.via
          ? snap.features.find((f) => f.feature_id === r.via)
          : undefined;
        const shut = via?.state ? `, ${via.state}` : "";
        const size = via ? opening(via) : "";
        const door = r.via ? ` through ${name(r.via)}${shut}${size}` : "";
        lines.push(`On to ${name(other)}${door}`);
      }
      return { areaId: a.area_id, label: a.label, lines };
    });
}

/** `[0, 4]` -> `"A5"` (the server's square labels). */
export function label([col, row]: Square): string {
  let letters = "";
  let n = col + 1;
  while (n > 0) {
    const rem = (n - 1) % 26;
    letters = String.fromCharCode(65 + rem) + letters;
    n = Math.floor((n - 1) / 26);
  }
  return `${letters}${row + 1}`;
}

/** `"A5"` -> `[0, 4]`; `null` for anything else. */
export function parseLabel(text: string): Square | null {
  const m = /^([A-Z]{1,2})([1-9][0-9]{0,2})$/.exec(text);
  if (!m || m[1] === undefined) return null;
  let col = 0;
  for (const ch of m[1]) col = col * 26 + (ch.charCodeAt(0) - 64);
  return [col - 1, Number(m[2]) - 1];
}

export function sameSquare(a: Square, b: Square): boolean {
  return a[0] === b[0] && a[1] === b[1];
}

/** How many squares wide a door is drawn (the server's rounding). */
export function doorSquares(f: MapFeature): number {
  const feet = f.width_ft ?? DOOR_WIDTH_FT;
  return Math.max(1, Math.floor((2 * feet + 5) / 10));
}

function doorOn(snap: MapSnapshot, edge: MapEdge): MapFeature | undefined {
  return snap.features.find((f) => {
    if (f.edge === null || f.edge.orient !== edge.orient) return false;
    const along = edge.orient === "h" ? "col" : "row";
    const across = edge.orient === "h" ? "row" : "col";
    const by = edge[along] - f.edge[along];
    return f.edge[across] === edge[across] && by >= 0 && by < doorSquares(f);
  });
}

/** Whether a wall the party knows of stands between two orthogonal
 * neighbours. A door's line is a wall in the wall layer, but the door can be
 * passed, so it doesn't block a drawn step. Nor does a wall that ends below
 * someone walking from *low* to *high* ft up, or the other way. */
function walled(
  snap: MapSnapshot,
  a: Square,
  b: Square,
  low: number,
  high = low,
): boolean {
  let edge: MapEdge;
  if (a[1] === b[1]) {
    edge = { orient: "v", col: Math.max(a[0], b[0]), row: a[1] };
    if (snap.vwalls[edge.row]?.[edge.col] !== "|") return false;
  } else {
    edge = { orient: "h", col: a[0], row: Math.max(a[1], b[1]) };
    if (snap.hwalls[edge.row]?.[edge.col] !== "-") return false;
  }
  const top = snap.wall_tops?.find(
    (w) =>
      w.edge.orient === edge.orient &&
      w.edge.col === edge.col &&
      w.edge.row === edge.row,
  )?.top_ft;
  if (typeof top === "number" && low >= top) return false;
  const door = doorOn(snap, edge);
  if (door === undefined) return true;
  // A climb is on the lower side, so the line is crossed as high as it goes.
  const at = high - low > FEET_PER_SQUARE ? high : low;
  if (typeof top === "number" && at >= top) return false;
  return aboveDoor(snap, door, at, top);
}

/** Whether someone walking *low* ft up over *door* meets the wall above its
 * opening, in a wall that reaches *top*. */
function aboveDoor(
  snap: MapSnapshot,
  door: MapFeature,
  low: number,
  top?: number | "full",
): boolean {
  const edge = door.edge;
  if (edge === null) return false;
  const sides: Square[] = [
    [edge.col, edge.row],
    edge.orient === "v" ? [edge.col - 1, edge.row] : [edge.col, edge.row - 1],
  ];
  const sill =
    door.bottom_ft ??
    Math.max(0, ...sides.map((s) => surfacesAt(snap, s)[0] ?? 0));
  const opening = sill + (door.height_ft ?? DOOR_HEIGHT_FT);
  if (typeof top === "number" && top <= opening) return false;
  return low > sill && low + FEET_PER_SQUARE > opening;
}

/** A single step the drawing allows (the server checks it again), by someone
 * from *low* to *high* ft up along it. */
export function stepAllowed(
  snap: MapSnapshot,
  a: Square,
  b: Square,
  low = 0,
  high = low,
): boolean {
  const dc = b[0] - a[0];
  const dr = b[1] - a[1];
  if (Math.max(Math.abs(dc), Math.abs(dr)) !== 1) return false;
  if (dc === 0 || dr === 0) return !walled(snap, a, b, low, high);
  const viaCol: Square = [b[0], a[1]];
  const viaRow: Square = [a[0], b[1]];
  return (
    !walled(snap, a, viaCol, low, high) &&
    !walled(snap, viaCol, b, low, high) &&
    !walled(snap, a, viaRow, low, high) &&
    !walled(snap, viaRow, b, low, high)
  );
}

/** Whether two routes visit the same squares in the same order. */
export function samePath(a: Square[], b: Square[] | null): boolean {
  return (
    b !== null &&
    a.length === b.length &&
    a.every((sq, i) => {
      const other = b[i];
      return other !== undefined && sameSquare(sq, other);
    })
  );
}

/** The route the server priced from the mover's square to *target*, or
 * `null` when it isn't reachable. Cost, Dash and the one free door depend on
 * the way taken, so a route rebuilt from per-square costs can differ from
 * the priced one; the far tap uses the server's route as it is. */
export function traceRoute(
  allowance: SceneAllowance,
  start: Square,
  target: Square,
): Square[] | null {
  const labels = allowance.routes[label(target)];
  if (labels === undefined) return null;
  const route: Square[] = [];
  for (const text of labels) {
    const sq = parseLabel(text);
    if (sq === null) return null;
    route.push(sq);
  }
  const first = route[0];
  return first !== undefined && sameSquare(first, start) ? route : null;
}

/** The route after a tap on *target*: a tap on the route cuts it back
 * there, a tap beside its end adds one square, where *steps* says it can,
 * and a far tap fills the server's route to the target (path drawing doc). */
export function extendRoute(
  snap: MapSnapshot,
  allowance: SceneAllowance,
  route: Square[],
  target: Square,
  steps: (a: Square, b: Square) => boolean = (a, b) => stepAllowed(snap, a, b),
): Square[] {
  const first = route[0];
  const last = route[route.length - 1];
  if (first === undefined || last === undefined) return route;
  const at = route.findIndex((s) => sameSquare(s, target));
  if (at >= 0) return route.slice(0, at + 1);
  if (steps(last, target)) return [...route, target];
  const traced = traceRoute(allowance, first, target);
  if (traced === null) return route;
  const through = traced.findIndex((s) => sameSquare(s, last));
  return through >= 0 ? [...route, ...traced.slice(through + 1)] : traced;
}

/** The mover's square in the view, if it has one. */
export function moverSquare(
  snap: MapSnapshot,
  allowance: SceneAllowance | null | undefined,
): Square | null {
  if (!allowance) return null;
  return (
    snap.tokens.find((t) => t.token_id === allowance.token_id)?.square ?? null
  );
}

// -- heights (issue #211, flight) -------------------------------------------

/** How far across a square is, and how high a creature filling one. */
const FEET_PER_SQUARE = 5;
/** How far one step through the air may rise or sink, in feet. */
export const FLIGHT_STEP_FT = 5;
/** The most squares one move may hold, as the server accepts. */
export const MAX_ROUTE_SQUARES = 64;

function holds(squares: Square[], sq: Square): boolean {
  return squares.some((s) => sameSquare(s, sq));
}

/** The floor itself at *sq*, or a pit's, with nothing raised. */
function groundAt(snap: MapSnapshot, sq: Square): number {
  const pit = snap.pits.find((p) => holds(p.squares, sq));
  return pit ? -pit.depth_ft : 0;
}

/** Every height someone can stand at on *sq*, lowest first. A raised level
 * whose underside isn't known counts as solid, as on the server. */
export function surfacesAt(snap: MapSnapshot, sq: Square): number[] {
  const levels = snap.levels.filter((lv) => holds(lv.squares, sq));
  const floor = Math.max(
    groundAt(snap, sq),
    ...levels
      .filter((lv) => lv.underside_ft === undefined)
      .map((lv) => lv.height_ft),
  );
  const over = levels
    .filter((lv) => lv.underside_ft !== undefined && lv.height_ft > floor)
    .map((lv) => lv.height_ft);
  return [...new Set([floor, ...over])].sort((a, b) => a - b);
}

/** The squares on the map beneath someone *footprint* squares across whose
 * north-west square is *sq*. */
export function squaresUnder(
  snap: MapSnapshot,
  sq: Square,
  footprint: number,
): Square[] {
  const out: Square[] = [];
  for (let r = sq[1]; r < sq[1] + footprint; r++)
    for (let c = sq[0]; c < sq[0] + footprint; c++)
      if (c < snap.width && r < snap.height) out.push([c, r]);
  return out;
}

/** The surface beneath someone at *z* ft over *sq*: the highest of those
 * under their squares. */
export function surfaceBelow(
  snap: MapSnapshot,
  sq: Square,
  z: number,
  footprint = 1,
): number {
  const each = squaresUnder(snap, sq, footprint).map((s) => {
    const found = surfacesAt(snap, s);
    const under = found.filter((h) => h <= z);
    return under[under.length - 1] ?? found[0] ?? 0;
  });
  return each.length > 0 ? Math.max(...each) : 0;
}

/** The known ceiling over *sq*. */
function ceilingOver(snap: MapSnapshot, [c, r]: Square): number | undefined {
  return snap.areas.find(
    ({ bounds: [c0, r0, w, h] }) =>
      c >= c0 && c < c0 + w && r >= r0 && r < r0 + h,
  )?.ceiling_ft;
}

/** The most feet up someone who is *z* ft up over *sq* gets there, beneath
 * the ceiling and whatever is raised over them; `Infinity` where neither is
 * known. */
export function highestAt(
  snap: MapSnapshot,
  sq: Square,
  z: number,
  footprint = 1,
): number {
  const body = footprint * FEET_PER_SQUARE;
  let most = Infinity;
  for (const s of squaresUnder(snap, sq, footprint)) {
    most = Math.min(most, (ceilingOver(snap, s) ?? Infinity) - body);
    for (const lv of snap.levels)
      if (
        lv.underside_ft !== undefined &&
        lv.height_ft > z &&
        holds(lv.squares, s)
      )
        most = Math.min(most, lv.underside_ft - body);
  }
  return most;
}

/** Whether a step on foot can be drawn from *a* to *b*: no wall between them
 * at those heights, and no climb through a level over the lower one. */
function walks(snap: MapSnapshot, a: Point, b: Point, footprint: number) {
  const [lower, higher] = a.z < b.z ? [a, b] : [b, a];
  const through =
    lower.z !== higher.z &&
    squaresUnder(snap, lower.square, footprint).some((s) =>
      snap.levels.some(
        (lv) =>
          lv.underside_ft !== undefined &&
          lv.underside_ft >= lower.z &&
          lv.underside_ft <= higher.z &&
          holds(lv.squares, s),
      ),
    );
  return !through && stepAllowed(snap, a.square, b.square, lower.z, higher.z);
}

/** The heights a walker *footprint* squares across can stand at on *sq*,
 * lowest first: each surface with the space above it for their whole body.
 * Where none has, the top one, as on the server. */
export function footingsAt(
  snap: MapSnapshot,
  sq: Square,
  footprint = 1,
): number[] {
  const squares = squaresUnder(snap, sq, footprint);
  const each = squares.flatMap((s) => surfacesAt(snap, s));
  const body = footprint * FEET_PER_SQUARE;
  const floor = Math.max(...squares.map((s) => groundAt(snap, s)));
  const ceiling = Math.min(
    ...squares.map((s) => ceilingOver(snap, s) ?? Infinity),
  );
  const fits = (z: number) =>
    // Above the floor a low ceiling leaves no room; on it, it is a crawl.
    (z <= floor || z + body <= ceiling) &&
    !squares.some((s) =>
      snap.levels.some(
        (lv) =>
          lv.underside_ft !== undefined &&
          holds(lv.squares, s) &&
          lv.height_ft > (surfacesAt(snap, s)[0] ?? 0) &&
          lv.underside_ft < z + body &&
          z < lv.height_ft,
      ),
    );
  const options = [
    ...new Set(each.map((h) => surfaceBelow(snap, sq, h, footprint))),
  ]
    .filter(fits)
    .sort((a, b) => a - b);
  return options.length > 0 ? options : [Math.max(0, ...each)];
}

/** How high a token is; 0 for one with no square. */
export function tokenHeight(snap: MapSnapshot, token: MapToken): number {
  if (token.z_ft !== undefined) return token.z_ft;
  if (token.square === null) return 0;
  return surfaceBelow(snap, token.square, Infinity, token.footprint);
}

/** How far above the surface below it a token is: 0 when it stands. */
export function feetInTheAir(snap: MapSnapshot, token: MapToken): number {
  if (token.square === null) return 0;
  const z = tokenHeight(snap, token);
  return z - surfaceBelow(snap, token.square, z, token.footprint);
}

/** The raised level a token stands beneath, if any. */
export function overhead(snap: MapSnapshot, token: MapToken): MapLevel | null {
  const at = token.square;
  if (at === null || token.z_ft === undefined) return null;
  const z = token.z_ft;
  const under = squaresUnder(snap, at, token.footprint ?? 1);
  return (
    snap.levels.find(
      (lv) =>
        lv.underside_ft !== undefined &&
        under.some((s) => holds(lv.squares, s)) &&
        lv.underside_ft >= z,
    ) ?? null
  );
}

/** Part of a drawn move: squares moved one way, all on foot or all heading
 * for one height. */
export interface Leg {
  squares: Square[];
  /** The height to fly at, or `null` on foot. */
  flyAt: number | null;
  /** On foot, where there is a choice: on top of what is raised, or beneath
   * it. Left out, the surface nearest the last. */
  onTop?: boolean;
  /** How many of its squares were drawn when that was chosen. */
  chosenAt?: number;
}

export interface Point {
  square: Square;
  z: number;
}

/** The points a drawn move goes through. A leg through the air climbs or
 * sinks 5 ft for each square until it is at its height, and what is left of
 * the climb at its end is straight up or down there. */
export function pathOf(
  snap: MapSnapshot,
  start: Square,
  startZ: number,
  legs: Leg[],
  footprint = 1,
): Point[] {
  const path: Point[] = [{ square: start, z: startZ }];
  let at = path[0] as Point;
  const go = (square: Square, z: number) => {
    at = { square, z };
    path.push(at);
  };
  const toward = (goal: number) =>
    at.z + Math.max(-FLIGHT_STEP_FT, Math.min(FLIGHT_STEP_FT, goal - at.z));
  for (const leg of legs) {
    const goal = leg.flyAt;
    for (const square of leg.squares) {
      if (goal !== null) go(square, toward(goal));
      else go(square, walkedHeight(snap, at, square, footprint, leg.onTop));
    }
    while (goal !== null && at.z !== goal) go(at.square, toward(goal));
  }
  return path;
}

/** How high a walker steps onto *square* from *from*: the nearest surface,
 * or the one chosen; over a pit it isn't in, it jumps from where it is,
 * unless a level crosses the pit there. */
function walkedHeight(
  snap: MapSnapshot,
  from: Point,
  square: Square,
  footprint: number,
  onTop?: boolean,
): number {
  const found = footingsAt(snap, square, footprint);
  const picked =
    onTop === undefined || found.length === 1
      ? nearest(found, from.z)
      : ((onTop ? found[found.length - 1] : found[0]) ?? 0);
  const pit = snap.pits.find((p) => holds(p.squares, square));
  if (!pit || (from.z === -pit.depth_ft && holds(pit.squares, from.square)))
    return picked;
  if (picked === -pit.depth_ft) return from.z;
  // Only a step up or down leads onto a bridge no one chose; something solid
  // to the pit's floor leaves no pit there.
  const open = surfacesAt(snap, square)[0] === -pit.depth_ft;
  return onTop || !open || Math.abs(picked - from.z) <= FEET_PER_SQUARE
    ? picked
    : from.z;
}

function nearest(found: number[], z: number): number {
  let best = found[0] ?? 0;
  for (const h of found) if (Math.abs(h - z) < Math.abs(best - z)) best = h;
  return best;
}

/** Whether a drawn move needs its heights sent: it leaves the ground, or
 * takes a surface a plain walk wouldn't. */
export function needsHeights(
  snap: MapSnapshot,
  path: Point[],
  footprint = 1,
): boolean {
  const first = path[0];
  if (first === undefined) return false;
  if (first.z !== surfaceBelow(snap, first.square, first.z, footprint))
    return true;
  let from = first;
  return path.slice(1).some((p) => {
    if (sameSquare(p.square, from.square)) return true;
    const z = walkedHeight(snap, from, p.square, footprint);
    from = { square: p.square, z };
    return p.z !== z;
  });
}

/** The squares from *a* to *b* as a flier goes: diagonals first. */
export function straightLine(a: Square, b: Square): Square[] {
  const out: Square[] = [];
  let [c, r] = a;
  while (c !== b[0] || r !== b[1]) {
    c += Math.sign(b[0] - c);
    r += Math.sign(b[1] - r);
    out.push([c, r]);
  }
  return out;
}

/** The squares of a drawn move, its start first. */
export function squaresOf(start: Square, legs: Leg[]): Square[] {
  return [start, ...legs.flatMap((leg) => leg.squares)];
}

/** The legs after a tap on *target*, as `extendRoute` does on foot; a
 * flight goes straight there. */
export function extendLegs(
  snap: MapSnapshot,
  allowance: SceneAllowance,
  start: Square,
  legs: Leg[],
  target: Square,
  startZ = 0,
  footprint = 1,
): Leg[] {
  const last = legs[legs.length - 1];
  if (last === undefined) return legs;
  const before = squaresOf(start, legs);
  const at = before.findIndex((s) => sameSquare(s, target));
  if (at >= 0) return cutLegs(legs, at);
  if (last.flyAt !== null) {
    const from = before[before.length - 1] ?? start;
    // From where someone in the air is, at the height they are, the map
    // offers the way round what is there.
    const offered =
      before.length === 1 &&
      last.flyAt === startZ &&
      surfaceBelow(snap, start, startZ, footprint) !== startZ
        ? traceRoute(allowance, start, target)
        : null;
    if (offered !== null)
      return [...legs.slice(0, -1), { ...last, squares: offered.slice(1) }];
    return [
      ...legs.slice(0, -1),
      { ...last, squares: [...last.squares, ...straightLine(from, target)] },
    ];
  }
  // One more step goes at the height the walk has got to, and the one it
  // would take next: on a bridge, over a low wall.
  const path = pathOf(snap, start, startZ, legs, footprint);
  const from = path[path.length - 1] ?? { square: start, z: startZ };
  const next = (at: Point, square: Square): Point => ({
    square,
    z: walkedHeight(snap, at, square, footprint, last.onTop),
  });
  const beside = Math.max(
    Math.abs(from.square[0] - target[0]),
    Math.abs(from.square[1] - target[1]),
  );
  const standing = surfaceBelow(snap, start, startZ, footprint) === startZ;
  if (beside > 1 && (!standing || legs.some((leg) => leg.flyAt !== null))) {
    // The server's routes start where the move does, on foot: from the end of
    // a flight the walk goes straight on, as far as the target or not at all.
    let here = from;
    const line = straightLine(from.square, target);
    for (const square of line) {
      const there = next(here, square);
      if (!walks(snap, here, there, footprint)) return legs;
      here = there;
    }
    return [
      ...legs.slice(0, -1),
      { ...last, squares: [...last.squares, ...line] },
    ];
  }
  const after = extendRoute(snap, allowance, before, target, () =>
    walks(snap, from, next(from, target), footprint),
  );
  const kept = before.every((s, i) => {
    const other = after[i];
    return other !== undefined && sameSquare(s, other);
  });
  if (kept) {
    const more = after.slice(before.length);
    return [
      ...legs.slice(0, -1),
      { ...last, squares: [...last.squares, ...more] },
    ];
  }
  if (legs.some((leg) => leg.flyAt !== null)) return legs;
  // The server's own route replaced the drawing.
  return [{ ...last, squares: after.slice(1) }];
}

/** The legs once the player says which side of a balcony the drawn move ends
 * on. A choice covers the line back to the last one, or to where this balcony
 * begins: later choices never change squares already chosen, and a walk that
 * was on top by itself stays there until the end. */
export function chooseSide(
  snap: MapSnapshot,
  start: Square,
  startZ: number,
  legs: Leg[],
  onTop: boolean,
  footprint = 1,
): Leg[] {
  const last = legs[legs.length - 1];
  if (last === undefined) return legs;
  const { squares } = last;
  const chosen = { flyAt: null, onTop, chosenAt: squares.length };
  const path = pathOf(snap, start, startZ, legs, footprint);
  const at = path[path.length - 1] ?? { square: start, z: startZ };
  const tops = footingsAt(snap, at.square, footprint);
  const open =
    last.onTop === undefined
      ? onTop || at.z !== tops[tops.length - 1]
      : squares.length <= (last.chosenAt ?? 0);
  if (open || squares.length < 2) {
    let from = squares.length;
    while (
      from > 0 &&
      footingsAt(snap, squares[from - 1] as Square, footprint).length > 1
    )
      from -= 1;
    if (from === 0 || from === squares.length)
      return [...legs.slice(0, -1), { ...last, ...chosen }];
    const here = squares.slice(from);
    return [
      ...legs.slice(0, -1),
      { ...last, squares: squares.slice(0, from) },
      { squares: here, ...chosen, chosenAt: here.length },
    ];
  }
  return [
    ...legs.slice(0, -1),
    { ...last, squares: squares.slice(0, -1) },
    { squares: squares.slice(-1), ...chosen, chosenAt: 1 },
  ];
}

/** *legs* cut back to the *count*-th square after the start, with the climb
 * or landing drawn there. */
function cutLegs(legs: Leg[], count: number): Leg[] {
  const out: Leg[] = [];
  let left = count;
  for (const leg of legs) {
    if (out.length > 0 && left === 0 && leg.squares.length > 0) break;
    out.push({ ...leg, squares: leg.squares.slice(0, left) });
    left -= leg.squares.length;
    if (left < 0) break;
  }
  return out;
}
