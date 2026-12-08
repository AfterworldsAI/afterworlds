/**
 * Issue #211 (mapper M1): the scene map on graph paper, and drawing a move.
 *
 * Display only. Opening, closing or auto-opening the map changes no Turn:
 * Sojourn consults the scene on every Turn either way, and reading the view
 * writes nothing. A drawn route goes to the server with the hash of the view
 * it was drawn on; the server walks it again and decides what happens.
 *
 * Look (graph-paper doc): straight grid lines, Rough.js wobble on walls and
 * features only (orderly for worked stone, looser for natural rock),
 * charcoal crosshatching for solid rock, lettered SVG tokens. In the Dark
 * look (mapper-dark-mode doc) the same drawing turns blueprint: deep blue
 * paper, pale lines and ink. Only colours change between looks, from
 * mapPalette.ts; every shape, dash and size is the same.
 */
import { useContext, useEffect, useMemo, useRef, useState } from "react";
import rough from "roughjs";

import { api, ApiRequestError } from "./api/client";
import type {
  MovePath,
  PlayerRoute,
  SceneAllowance,
  SceneView,
} from "./api/client";
import { localStorageState } from "./localStorage";
import {
  asSnapshot,
  extendRoute,
  label,
  moverSquare,
  parseLabel,
  samePath,
  sameSquare,
  sketch,
  sunRuns,
  traceRoute,
} from "./mapModel";
import type { MapSnapshot, Square, SunRun } from "./mapModel";
import { paletteFor, type MapPalette } from "./mapPalette";
import { ThemeContext } from "./theme";

const CELL = 28;
const PAD = 18;

const generator = rough.generator();

function seedFor(key: string): number {
  let h = 2166136261;
  for (let i = 0; i < key.length; i++) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) % 2147483646 || 1;
}

function roughPaths(
  drawable: ReturnType<typeof generator.line>,
  key: string,
): JSX.Element[] {
  return generator
    .toPaths(drawable)
    .map((p, i) => (
      <path
        key={`${key}-${i}`}
        d={p.d}
        stroke={p.stroke}
        strokeWidth={p.strokeWidth}
        fill={p.fill ?? "none"}
      />
    ));
}

function areaSetting(snap: MapSnapshot, sq: Square): "worked" | "natural" {
  const area = snap.areas.find(
    (a) =>
      sq[0] >= a.bounds[0] &&
      sq[0] < a.bounds[0] + a.bounds[2] &&
      sq[1] >= a.bounds[1] &&
      sq[1] < a.bounds[1] + a.bounds[3],
  );
  return area?.setting ?? "worked";
}

/** A Branching story's move: nothing is priced, the story judges it. */
const JUDGED = "The story judges how far you get.";

/** The server's warning on a square whose cheapest route needs Dash. */
const USES_DASH = "uses your Dash";

function usesDash(allowance: SceneAllowance, square: string): boolean {
  return allowance.warnings[square] === USES_DASH;
}

function x(col: number): number {
  return PAD + col * CELL;
}
function y(row: number): number {
  return PAD + row * CELL;
}

/** How strongly the sun and shade washes tint the paper: the same in both
 * looks, so only colours differ between them. */
const SUN_WASH_OPACITY = 0.3;

/** The dot and hatch patterns for sun and shade, under *prefix* so two maps
 * on one page keep their own. */
function SunPatterns({
  prefix,
  palette,
}: {
  prefix: string;
  palette: MapPalette;
}) {
  return (
    <defs>
      <pattern
        id={`${prefix}-sun`}
        width={7}
        height={7}
        patternUnits="userSpaceOnUse"
      >
        <circle cx={3.5} cy={3.5} r={0.9} fill={palette.sunDot} />
      </pattern>
      <pattern
        id={`${prefix}-shade`}
        width={6}
        height={6}
        patternUnits="userSpaceOnUse"
        patternTransform="rotate(45)"
      >
        <line
          x1={0}
          y1={0}
          x2={0}
          y2={6}
          stroke={palette.shadeHatch}
          strokeWidth={1}
        />
      </pattern>
    </defs>
  );
}

/** One run of sun or shade: the wash, then its pattern over it. */
function SunPatch({
  prefix,
  palette,
  mark,
  px,
  py,
  w,
  h,
}: {
  prefix: string;
  palette: MapPalette;
  mark: SunRun["mark"];
  px: number;
  py: number;
  w: number;
  h: number;
}) {
  const sunlit = mark === "sunlit";
  return (
    <g data-sun={mark}>
      <rect
        x={px}
        y={py}
        width={w}
        height={h}
        fill={sunlit ? palette.sunWash : palette.shadeWash}
        opacity={SUN_WASH_OPACITY}
      />
      <rect
        x={px}
        y={py}
        width={w}
        height={h}
        fill={`url(#${prefix}-${sunlit ? "sun" : "shade"})`}
      />
    </g>
  );
}

/** Sun and shade the story established (mapper-sun-and-shade doc), drawn
 * under everything else so it never hides a wall, symbol or token. */
function SunShading({
  runs,
  prefix,
  palette,
}: {
  runs: SunRun[];
  prefix: string;
  palette: MapPalette;
}) {
  if (runs.length === 0) return null;
  return (
    <g aria-hidden="true">
      <SunPatterns prefix={prefix} palette={palette} />
      {runs.map((run) => (
        <SunPatch
          key={`sun-${run.col}-${run.row}`}
          prefix={prefix}
          palette={palette}
          mark={run.mark}
          px={x(run.col)}
          py={y(run.row)}
          w={run.length * CELL}
          h={CELL}
        />
      ))}
    </g>
  );
}

/** The key under the map, only for what the map shows. */
function SunKey({
  runs,
  prefix,
  palette,
}: {
  runs: SunRun[];
  prefix: string;
  palette: MapPalette;
}) {
  const marks = (["sunlit", "shade"] as const).filter((m) =>
    runs.some((r) => r.mark === m),
  );
  if (marks.length === 0) return null;
  return (
    <ul
      className="map-sun-key"
      aria-label="Key"
      style={{ listStyle: "none", display: "flex", gap: "1em", padding: 0 }}
    >
      {marks.map((mark) => (
        <li
          key={mark}
          data-sun-key={mark}
          style={{ display: "flex", alignItems: "center", gap: "0.3em" }}
        >
          <svg width={18} height={14} aria-hidden="true">
            <SunPatterns prefix={`${prefix}-key-${mark}`} palette={palette} />
            <SunPatch
              prefix={`${prefix}-key-${mark}`}
              palette={palette}
              mark={mark}
              px={0}
              py={0}
              w={18}
              h={14}
            />
          </svg>
          {mark === "sunlit" ? "Sun" : "Shade"}
        </li>
      ))}
    </ul>
  );
}

function Paper({
  snap,
  mapId,
  palette,
}: {
  snap: MapSnapshot;
  mapId: string;
  palette: MapPalette;
}) {
  const elements = useMemo(() => {
    const INK = palette.ink;
    const out: JSX.Element[] = [];
    const opts = (key: string, sq: Square) => {
      const natural = areaSetting(snap, sq) === "natural";
      return {
        seed: seedFor(`${mapId}:${key}`),
        stroke: INK,
        strokeWidth: 2,
        roughness: natural ? 1.8 : 0.6,
        bowing: natural ? 2 : 0.5,
      };
    };
    // An area the story has only described: a pencilled outline of the
    // ground it is held to, with its name (issue #211 M4).
    for (const a of snap.areas) {
      if (a.level !== "coarse") continue;
      const [c0, r0, w, h] = a.bounds;
      out.push(
        <rect
          key={`sketch-${a.area_id}`}
          x={x(c0)}
          y={y(r0)}
          width={w * CELL}
          height={h * CELL}
          fill="none"
          stroke={palette.sketchLine}
          strokeWidth={1}
          strokeDasharray="5 4"
        />,
        <text
          key={`sketch-label-${a.area_id}`}
          x={x(c0) + 6}
          y={y(r0) + 16}
          fontSize={13}
          fontFamily="Georgia, serif"
          fill={palette.sketchText}
        >
          {a.label}
        </text>,
      );
    }
    snap.terrain.forEach((line, r) => {
      [...line].forEach((ch, c) => {
        if (ch === "#") {
          const key = `rock-${c}-${r}`;
          out.push(
            ...roughPaths(
              generator.rectangle(x(c), y(r), CELL, CELL, {
                ...opts(key, [c, r]),
                strokeWidth: 0.6,
                fill: INK,
                fillStyle: "cross-hatch",
                hachureGap: 5,
              }),
              key,
            ),
          );
        } else if (ch === "~") {
          out.push(
            <path
              key={`water-${c}-${r}`}
              d={`M${x(c) + 4} ${y(r) + 14} q5 -5 10 0 t10 0`}
              stroke={palette.water}
              fill="none"
            />,
          );
        } else if (ch === ",") {
          out.push(
            <path
              key={`rough-${c}-${r}`}
              d={`M${x(c) + 8} ${y(r) + 18} l2 -6 M${x(c) + 16} ${y(r) + 20} l2 -6`}
              stroke={palette.rough}
            />,
          );
        }
      });
    });
    snap.hwalls.forEach((line, r) => {
      [...line].forEach((ch, c) => {
        if (ch !== "-") return;
        const key = `hw-${c}-${r}`;
        out.push(
          ...roughPaths(
            generator.line(x(c), y(r), x(c + 1), y(r), opts(key, [c, r])),
            key,
          ),
        );
      });
    });
    snap.vwalls.forEach((line, r) => {
      [...line].forEach((ch, c) => {
        if (ch !== "|") return;
        const key = `vw-${c}-${r}`;
        out.push(
          ...roughPaths(
            generator.line(x(c), y(r), x(c), y(r + 1), opts(key, [c, r])),
            key,
          ),
        );
      });
    });
    for (const pit of snap.pits) {
      for (const [c, r] of pit.squares) {
        const key = `pit-${pit.pit_id}-${c}-${r}`;
        out.push(
          ...roughPaths(
            generator.rectangle(x(c) + 3, y(r) + 3, CELL - 6, CELL - 6, {
              ...opts(key, [c, r]),
              strokeWidth: 1.2,
              fill: INK,
              fillStyle: "hachure",
              hachureGap: 4,
            }),
            key,
          ),
        );
      }
    }
    for (const f of snap.features) {
      if (f.edge) {
        const { orient, col, row } = f.edge;
        const open = f.state === "open";
        const key = `door-${f.feature_id}`;
        const [x1, y1, w, h] =
          orient === "v"
            ? [x(col) - 3, y(row) + 6, 6, CELL - 12]
            : [x(col) + 6, y(row) - 3, CELL - 12, 6];
        out.push(
          <rect
            key={`${key}-gap`}
            x={x1}
            y={y1}
            width={w}
            height={h}
            fill={palette.paper}
          />,
          ...roughPaths(
            generator.rectangle(x1, y1, w, h, {
              ...opts(key, [col, row]),
              strokeWidth: 1.4,
              fill: open ? undefined : palette.closedDoor,
              fillStyle: "solid",
            }),
            key,
          ),
        );
      }
      for (const [c, r] of f.squares) {
        const key = `feat-${f.feature_id}-${c}-${r}`;
        out.push(
          ...roughPaths(
            generator.circle(x(c) + CELL / 2, y(r) + CELL / 2, CELL - 8, {
              ...opts(key, [c, r]),
              strokeWidth: 1.4,
            }),
            key,
          ),
        );
      }
    }
    return out;
  }, [snap, mapId, palette]);
  return <g aria-hidden="true">{elements}</g>;
}

export default function MapView({
  storyId,
  refreshKey,
  disabled,
  onSendMove,
  routeChoice = [],
}: {
  storyId: string;
  refreshKey: number;
  disabled: boolean;
  onSendMove: (movePath: MovePath) => Promise<boolean>;
  /**
   * The ways Sojourn is asking about (ADR-015b 15b-47), from the pending
   * decision: the map pops up to show them while the question stands, then
   * goes back to how the Sojourner had it. The answer is given with the
   * question's own buttons; the auto-open preference is never touched.
   */
  routeChoice?: PlayerRoute[];
}) {
  const [view, setView] = useState<SceneView | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [autoOpen, setAutoOpen] = useState(() =>
    localStorageState.getMapAutoOpen(),
  );
  const [open, setOpen] = useState(autoOpen);
  const [route, setRoute] = useState<Square[]>([]);
  const [dash, setDash] = useState(false);
  const [disengage, setDisengage] = useState(false);
  // Whether the map was open before a route choice popped it up; null while
  // no route choice is showing.
  const openBefore = useRef<boolean | null>(null);
  const asking = routeChoice.length > 0;
  const palette = paletteFor(useContext(ThemeContext).theme);

  useEffect(() => {
    if (asking && openBefore.current === null) {
      setOpen((was) => {
        openBefore.current = was;
        return true;
      });
    } else if (!asking && openBefore.current !== null) {
      const was = openBefore.current;
      openBefore.current = null;
      setOpen(was);
    }
  }, [asking]);

  useEffect(() => {
    let live = true;
    api
      .getScene(storyId)
      .then((v) => {
        if (!live) return;
        setView(v);
        setLoadError(null);
        setRoute([]);
        setDash(false);
      })
      .catch((err: unknown) => {
        if (!live) return;
        setLoadError(
          err instanceof ApiRequestError
            ? err.apiError.message
            : "The map couldn't be read.",
        );
      });
    return () => {
      live = false;
    };
  }, [storyId, refreshKey]);

  if (view === null) {
    return loadError ? (
      <p className="map-error" role="alert">
        {loadError}
      </p>
    ) : null;
  }

  const snap = asSnapshot(view.snapshot);
  const allowance = view.allowance ?? null;
  const sketched = sketch(snap);
  const sun = sunRuns(snap);
  const sunPrefix = `map-${view.map_id}`;
  const start = moverSquare(snap, allowance);
  const end = route.length > 1 ? (route[route.length - 1] ?? null) : null;
  // The allowance prices one route to each square. Cost and Dash depend on
  // the way taken, so its figures describe the drawn route only when it is
  // that route; any other route is priced by the server at Send.
  const priced =
    end && allowance && start
      ? samePath(route, traceRoute(allowance, start, end))
      : false;
  const endCost =
    priced && end && allowance ? allowance.costs[label(end)] : undefined;
  // The server says which squares need Dash: a Swim or Climb Speed can carry
  // a route past the walking Speed without it (glossary.speed › switching).
  const needsDash =
    priced && end && allowance !== null
      ? usesDash(allowance, label(end))
      : false;
  const warning =
    priced && end && allowance ? allowance.warnings[label(end)] : undefined;

  function tap(sq: Square) {
    if (disabled || !allowance || !start) return;
    if (route.length === 0) {
      if (sameSquare(sq, start)) setRoute([start]);
      else {
        const next = extendRoute(snap, allowance, [start], sq);
        setRoute(next.length > 1 ? next : []);
      }
      return;
    }
    setRoute(extendRoute(snap, allowance, route, sq));
  }

  async function send() {
    if (route.length < 2) return;
    const ok = await onSendMove({
      squares: route.map(label),
      dash,
      disengage,
      view_hash: view!.view_hash,
      schema_version: 1,
    });
    if (ok) {
      setRoute([]);
      setDash(false);
      setDisengage(false);
    }
  }

  const width = PAD * 2 + snap.width * CELL;
  const height = PAD * 2 + snap.height * CELL;

  return (
    <section className="map-view" aria-label="Scene map">
      <div className="map-controls">
        <button type="button" onClick={() => setOpen((o) => !o)}>
          {open ? "Hide map" : "Show map"}
        </button>{" "}
        <label>
          <input
            type="checkbox"
            checked={autoOpen}
            onChange={(e) => {
              setAutoOpen(e.target.checked);
              localStorageState.setMapAutoOpen(e.target.checked);
            }}
          />{" "}
          Open the map automatically
        </label>
      </div>
      {open && asking && (
        <p className="map-route-choice" role="status">
          Which way did you mean?{" "}
          {routeChoice.map((r) => `Path ${r.letter}: ${r.summary}`).join("; ")}.
          Choose below.
        </p>
      )}
      {open && (
        <>
          <svg
            role="img"
            aria-label={`Map of ${view.label}`}
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            style={{ background: palette.paper, maxWidth: "100%" }}
          >
            <SunShading runs={sun} prefix={sunPrefix} palette={palette} />
            {Array.from({ length: snap.width + 1 }, (_, c) => (
              <line
                key={`gc-${c}`}
                x1={x(c)}
                y1={y(0)}
                x2={x(c)}
                y2={y(snap.height)}
                stroke={palette.grid}
                strokeWidth={0.5}
              />
            ))}
            {Array.from({ length: snap.height + 1 }, (_, r) => (
              <line
                key={`gr-${r}`}
                x1={x(0)}
                y1={y(r)}
                x2={x(snap.width)}
                y2={y(r)}
                stroke={palette.grid}
                strokeWidth={0.5}
              />
            ))}
            {allowance &&
              Object.keys(allowance.costs).map((sq) => {
                const at = parseLabel(sq);
                if (at === null) return null;
                const [col, row] = at;
                return (
                  <rect
                    key={`reach-${sq}`}
                    data-reach={sq}
                    x={x(col)}
                    y={y(row)}
                    width={CELL}
                    height={CELL}
                    fill={
                      usesDash(allowance, sq)
                        ? palette.reachDash
                        : palette.reach
                    }
                    opacity={0.35}
                  />
                );
              })}
            <Paper snap={snap} mapId={view.map_id} palette={palette} />
            {route.length > 1 && (
              <polyline
                data-testid="route"
                points={route
                  .map(([c, r]) => `${x(c) + CELL / 2},${y(r) + CELL / 2}`)
                  .join(" ")}
                stroke={palette.route}
                strokeWidth={3}
                strokeDasharray="6 4"
                fill="none"
              />
            )}
            {routeChoice.map((choice, i) => {
              const squares = choice.squares
                .map(parseLabel)
                .filter((sq): sq is Square => sq !== null);
              const last = squares[squares.length - 1];
              if (last === undefined) return null;
              const ink = palette.choiceInks[i % palette.choiceInks.length];
              return (
                <g
                  key={`choice-${choice.letter}`}
                  data-testid={`route-choice-${choice.letter}`}
                  aria-label={`Path ${choice.letter}: ${choice.summary}`}
                >
                  <polyline
                    points={squares
                      .map(([c, r]) => `${x(c) + CELL / 2},${y(r) + CELL / 2}`)
                      .join(" ")}
                    stroke={ink}
                    strokeWidth={3}
                    strokeDasharray="2 4"
                    fill="none"
                  />
                  <circle
                    cx={x(last[0]) + CELL / 2}
                    cy={y(last[1]) + CELL / 2}
                    r={CELL / 3}
                    fill={palette.paper}
                    stroke={ink}
                    strokeWidth={2}
                  />
                  <text
                    x={x(last[0]) + CELL / 2}
                    y={y(last[1]) + CELL / 2 + 5}
                    textAnchor="middle"
                    fontSize={13}
                    fontFamily="Georgia, serif"
                    fill={ink}
                  >
                    {choice.letter}
                  </text>
                </g>
              );
            })}
            {snap.tokens
              .filter((t) => t.square !== null)
              .map((t) => {
                const [c, r] = t.square as Square;
                const party = t.side === "party";
                return (
                  <g key={t.token_id} aria-label={t.label || t.token_id}>
                    <circle
                      cx={x(c) + CELL / 2}
                      cy={y(r) + CELL / 2}
                      r={CELL / 2 - 3}
                      fill={party ? palette.ink : palette.paper}
                      stroke={palette.ink}
                      strokeWidth={1.5}
                    />
                    <text
                      x={x(c) + CELL / 2}
                      y={y(r) + CELL / 2 + 5}
                      textAnchor="middle"
                      fontSize={14}
                      fontFamily="Georgia, serif"
                      fill={party ? palette.paper : palette.ink}
                    >
                      {t.glyph}
                    </text>
                  </g>
                );
              })}
            {Array.from({ length: snap.height }, (_, r) =>
              Array.from({ length: snap.width }, (_, c) => (
                <rect
                  key={`hit-${c}-${r}`}
                  data-square={label([c, r])}
                  aria-label={label([c, r])}
                  x={x(c)}
                  y={y(r)}
                  width={CELL}
                  height={CELL}
                  fill="transparent"
                  onClick={() => tap([c, r])}
                />
              )),
            )}
          </svg>
          <SunKey runs={sun} prefix={sunPrefix} palette={palette} />
          {sketched.length > 0 && (
            <div className="map-sketch" aria-label="What the story has told of">
              {sketched.map((a) => (
                <div key={a.areaId} data-sketch={a.areaId}>
                  <p className="map-sketch-area">
                    {a.label}
                    {a.lines.length === 0 ? ": nothing more told of yet" : ""}
                  </p>
                  {a.lines.length > 0 && (
                    <ul>
                      {a.lines.map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          )}
          {allowance && allowance.judged && (
            <div className="map-move">
              <p>
                {end
                  ? `Route to ${label(end)}. ${JUDGED}`
                  : `Tap your square or a destination to draw a move. ${JUDGED}`}
              </p>
              <button
                type="button"
                disabled={disabled || route.length < 2}
                onClick={() => send()}
              >
                Send move
              </button>{" "}
              <button
                type="button"
                disabled={route.length === 0}
                onClick={() => setRoute([])}
              >
                Clear route
              </button>
            </div>
          )}
          {allowance && !allowance.judged && (
            <div className="map-move">
              <p>
                {end
                  ? `Route to ${label(end)}${
                      endCost !== undefined ? ` (${endCost} ft)` : ""
                    }.${priced ? "" : " Sojourn prices this route when you send it."}`
                  : "Tap your square or a destination to draw a move."}
                {warning ? ` ${warning}` : ""}
              </p>
              <label>
                <input
                  type="checkbox"
                  checked={dash}
                  disabled={disabled}
                  onChange={(e) => setDash(e.target.checked)}
                />{" "}
                Dash
              </label>{" "}
              <label>
                <input
                  type="checkbox"
                  checked={disengage}
                  disabled={disabled}
                  onChange={(e) => setDisengage(e.target.checked)}
                />{" "}
                Disengage
              </label>{" "}
              {needsDash && !dash && <span>This route needs a Dash.</span>}{" "}
              <button
                type="button"
                disabled={disabled || route.length < 2 || (needsDash && !dash)}
                onClick={() => send()}
              >
                Send move
              </button>{" "}
              <button
                type="button"
                disabled={route.length === 0}
                onClick={() => setRoute([])}
              >
                Clear route
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
