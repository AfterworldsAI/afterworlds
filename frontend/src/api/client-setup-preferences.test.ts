import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "./client";

function stub() {
  const bodies: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string, init?: RequestInit) => {
      bodies.push({ url, body: JSON.parse(init!.body as string) });
      return Promise.resolve(
        new Response("{}", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    }),
  );
  return bodies;
}

afterEach(() => vi.unstubAllGlobals());

describe("Accept character's standing preferences (#231)", () => {
  it("sends the player's preferences with the revision, and only the revision for a legacy call", async () => {
    const bodies = stub();
    await api.acceptCharacter("s1", 7, {
      primal_strength: ["stealth"],
      persistent_rage_hidden_initiative: "regain_expended_uses",
    });
    await api.acceptCharacter("s1", 8);
    expect(bodies).toEqual([
      {
        url: "/api/stories/s1/rpg/setup/accept-character",
        body: {
          expected_candidate_revision: 7,
          primal_strength: ["stealth"],
          persistent_rage_hidden_initiative: "regain_expended_uses",
        },
      },
      {
        url: "/api/stories/s1/rpg/setup/accept-character",
        body: { expected_candidate_revision: 8 },
      },
    ]);
  });
});
