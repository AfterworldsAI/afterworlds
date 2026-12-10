import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { localStorageState } from "./localStorage";

const STORAGE = /\b(local|session)Storage\./;

function listSourceFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      if (entry === "api") continue; // generated/client module, not app code
      out.push(...listSourceFiles(full));
    } else if (/\.(ts|tsx)$/.test(entry)) {
      out.push(full);
    }
  }
  return out;
}

describe("permitted-localStorage allowlist", () => {
  it("localStorage is touched only inside localStorage.ts", () => {
    const offenders = listSourceFiles(__dirname)
      .filter(
        (f) =>
          !f.endsWith("localStorage.ts") &&
          !f.endsWith(".test.ts") &&
          !f.endsWith(".test.tsx"),
      )
      .filter((f) => STORAGE.test(readFileSync(f, "utf-8")));
    expect(offenders).toEqual([]);
  });

  it("keeps a die face per story and request, and forgets it on sign-out", () => {
    const d10 = {
      class_record_key: "classes.fighter",
      class_level: 2,
      level: 2,
      die: "d10",
      event_id: "pending-1",
      forgo: false,
      schema_version: 1 as const,
    };
    expect(localStorageState.setDieFace("story-1", d10, 6)).toBe(true);
    expect(localStorageState.getDieFace("story-1", d10)).toBe(6);
    expect(localStorageState.getDieFace("story-2", d10)).toBeNull();
    // Another stored request, however alike, is not this one.
    expect(
      localStorageState.getDieFace("story-1", {
        ...d10,
        event_id: "pending-2",
      }),
    ).toBeNull();
    localStorageState.releaseDieFace("story-1", d10);
    expect(localStorageState.getDieFace("story-1", d10)).toBe(6);
    localStorageState.clearAccountState();
    expect(localStorageState.getDieFace("story-1", d10)).toBeNull();
  });

  it("round-trips draft text per story", () => {
    localStorageState.setDraft("story-1", "hello");
    expect(localStorageState.getDraft("story-1")).toBe("hello");
    localStorageState.setDraft("story-1", "");
    expect(localStorageState.getDraft("story-1")).toBe("");
  });

  it("round-trips last-selected story id", () => {
    localStorageState.setLastStoryId("story-42");
    expect(localStorageState.getLastStoryId()).toBe("story-42");
  });
});
