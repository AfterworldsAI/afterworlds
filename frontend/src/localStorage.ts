/**
 * The permitted browser-storage allowlist (Frontend State Discipline).
 * Exhaustive: last-selected story_id, unsent draft input per story, trivial
 * view preferences, and (sessionStorage, this tab only) the digital die face
 * drawn for a stored die request, so a reload cannot replace it (CRD Issue
 * 15d: no result is replaced on a retry). Nothing else may be persisted
 * client-side -- all other state is server-derived and re-fetched, never
 * reconstructed.
 */

import type { components } from "./api/schema";

type DieRequest = components["schemas"]["RpgDieRequestDTO"];

const LAST_STORY_KEY = "afterworlds:last-story-id";
const draftKey = (storyId: string) => `afterworlds:draft:${storyId}`;
const SIDEBAR_COLLAPSED_KEY = "afterworlds:sidebar-collapsed";
// Issue #211: a view preference only. Opening the map changes no Turn.
const MAP_AUTO_OPEN_KEY = "afterworlds:map-auto-open";
// A view preference only: light, dark, or the device's own setting.
const THEME_KEY = "afterworlds:theme";
const DIE_FACE_PREFIX = "afterworlds:die-face:";
// The stored request's own id: it survives sheet revisions, and any later
// request (even for the same class, level and die, or on a replacement
// sheet) has another.
const requestId = (r: DieRequest) => r.event_id;

export const localStorageState = {
  getLastStoryId: (): string | null => localStorage.getItem(LAST_STORY_KEY),
  setLastStoryId: (storyId: string): void =>
    localStorage.setItem(LAST_STORY_KEY, storyId),

  getDraft: (storyId: string): string =>
    localStorage.getItem(draftKey(storyId)) ?? "",
  setDraft: (storyId: string, text: string): void => {
    if (text) localStorage.setItem(draftKey(storyId), text);
    else localStorage.removeItem(draftKey(storyId));
  },

  // Prerequisite #205: on remote sign-out, forget which story and drafts the
  // previous account left, so the next account on this browser sees none.
  clearAccountState: (): void => {
    const keys = Array.from({ length: localStorage.length }, (_, i) =>
      localStorage.key(i),
    );
    for (const key of keys) {
      if (key === LAST_STORY_KEY || key?.startsWith("afterworlds:draft:")) {
        localStorage.removeItem(key);
      }
    }
    try {
      for (const key of Object.keys(sessionStorage)) {
        if (key.startsWith(DIE_FACE_PREFIX)) sessionStorage.removeItem(key);
      }
    } catch {
      // Unreadable storage holds nothing to forget.
    }
  },

  // The face held for this story's open die request, or null (none, another
  // request's, or storage unreadable).
  getDieFace: (storyId: string, request: DieRequest): number | null => {
    try {
      const raw = sessionStorage.getItem(DIE_FACE_PREFIX + storyId);
      if (!raw) return null;
      const held = JSON.parse(raw) as { id: string; face: number };
      return held.id === requestId(request) ? held.face : null;
    } catch {
      return null;
    }
  },
  // False when the face could not be kept: the caller must not draw on it,
  // and no copy is left that a later read could offer to send.
  setDieFace: (storyId: string, request: DieRequest, face: number): boolean => {
    try {
      sessionStorage.setItem(
        DIE_FACE_PREFIX + storyId,
        JSON.stringify({ id: requestId(request), face }),
      );
      if (localStorageState.getDieFace(storyId, request) === face) return true;
    } catch {
      // Not kept; removed below.
    }
    try {
      sessionStorage.removeItem(DIE_FACE_PREFIX + storyId);
    } catch {
      // Unwritable storage holds no copy of it either.
    }
    return false;
  },
  // Release this story's face unless it belongs to `keep` (the open request).
  releaseDieFace: (storyId: string, keep: DieRequest | null = null): void => {
    try {
      if (keep && localStorageState.getDieFace(storyId, keep) !== null) return;
      sessionStorage.removeItem(DIE_FACE_PREFIX + storyId);
    } catch {
      // Unreadable storage holds nothing this tab can send.
    }
  },

  getSidebarCollapsed: (): boolean =>
    localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "true",
  setSidebarCollapsed: (collapsed: boolean): void =>
    localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(collapsed)),

  getMapAutoOpen: (): boolean =>
    localStorage.getItem(MAP_AUTO_OPEN_KEY) === "true",
  setMapAutoOpen: (autoOpen: boolean): void =>
    localStorage.setItem(MAP_AUTO_OPEN_KEY, String(autoOpen)),

  getTheme: (): "device" | "light" | "dark" => {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "device";
  },
  setTheme: (theme: "device" | "light" | "dark"): void => {
    if (theme === "device") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, theme);
  },
};
