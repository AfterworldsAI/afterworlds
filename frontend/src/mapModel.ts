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
}

export interface MapArea {
  area_id: string;
  label: string;
  level: "coarse" | "gridded";
  setting: "worked" | "natural";
  indoors: boolean;
  bounds: [number, number, number, number];
}

export interface MapSnapshot {
  width: number;
  height: number;
  terrain: string[];
  hwalls: string[];
  vwalls: string[];
  areas: MapArea[];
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
        lines.push(`${is} here${near(t.token_id)}`);
      }
      for (const lv of snap.levels) {
        if (lv.squares.length > 0 || lv.area_id !== a.area_id) continue;
        const wall = lv.along ? ` along the ${lv.along} wall` : "";
        lines.push(
          `${name(lv.level_id)}: ${lv.kind}, ${lv.height_ft} ft up${wall}`,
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
        const door = r.via ? ` through ${name(r.via)}${shut}` : "";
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

function isDoorEdge(snap: MapSnapshot, edge: MapEdge): boolean {
  return snap.features.some(
    (f) =>
      f.edge !== null &&
      f.edge.orient === edge.orient &&
      f.edge.col === edge.col &&
      f.edge.row === edge.row,
  );
}

/** Whether a wall the party knows of stands between two orthogonal
 * neighbours. A door's line is a wall in the wall layer, but the door can be
 * passed, so it doesn't block a drawn step. */
function walled(snap: MapSnapshot, a: Square, b: Square): boolean {
  let edge: MapEdge;
  if (a[1] === b[1]) {
    edge = { orient: "v", col: Math.max(a[0], b[0]), row: a[1] };
    if (snap.vwalls[edge.row]?.[edge.col] !== "|") return false;
  } else {
    edge = { orient: "h", col: a[0], row: Math.max(a[1], b[1]) };
    if (snap.hwalls[edge.row]?.[edge.col] !== "-") return false;
  }
  return !isDoorEdge(snap, edge);
}

/** A single step the drawing allows (the server checks it again). */
export function stepAllowed(snap: MapSnapshot, a: Square, b: Square): boolean {
  const dc = b[0] - a[0];
  const dr = b[1] - a[1];
  if (Math.max(Math.abs(dc), Math.abs(dr)) !== 1) return false;
  if (dc === 0 || dr === 0) return !walled(snap, a, b);
  const viaCol: Square = [b[0], a[1]];
  const viaRow: Square = [a[0], b[1]];
  return (
    !walled(snap, a, viaCol) &&
    !walled(snap, viaCol, b) &&
    !walled(snap, a, viaRow) &&
    !walled(snap, viaRow, b)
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
 * there, a tap beside its end adds one square, and a far tap fills the
 * server's route to the target (path drawing doc). */
export function extendRoute(
  snap: MapSnapshot,
  allowance: SceneAllowance,
  route: Square[],
  target: Square,
): Square[] {
  const first = route[0];
  const last = route[route.length - 1];
  if (first === undefined || last === undefined) return route;
  const at = route.findIndex((s) => sameSquare(s, target));
  if (at >= 0) return route.slice(0, at + 1);
  if (stepAllowed(snap, last, target)) return [...route, target];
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
