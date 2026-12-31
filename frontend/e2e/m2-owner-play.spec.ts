import {
  expect,
  test,
  type APIRequestContext,
  type Page,
  type Response,
} from "@playwright/test";

/**
 * CRD Issue 15d (#231) M2 Owner route in the BUILT app. The story, its
 * scripted GameMaster, backend dice and checks are the runner's
 * (tests/ingestion/mechanical/m2_owner_play.py), served by
 * review-15d-m2/m2-owner-play/e2e_server.py in browser mode on a disposable
 * copy of M2_OWNER_STORE (the selected release's store). This test does the
 * player's part: it creates the story, sends every setup message and Turn,
 * confirms the world and package, accepts Brakka, saves Player rolls, enters
 * the hero's own dice in the roll panel (the terminal's defaults, which each
 * prompt names), answers its choices, asks for narration, levels up and
 * reloads after the restart. Each runner prompt is then answered at its
 * default. The runner's own checks must all pass, with nothing blocked.
 *
 * Run (M2_OWNER_STORE set, frontend/dist built):
 *   npm --prefix frontend run e2e -- --config playwright.m2-owner-play.config.ts
 */

const CONTROL = "http://127.0.0.1:8028";
const TITLE = "M2 Ford";

type Prompt = {
  seq?: number;
  key?: string;
  question?: string;
  busy?: boolean;
  done?: boolean;
  results?: [string, boolean | null][];
  blocked?: [string, string][];
  crashed?: string;
  log?: string[];
};

//: The longest the runner may stay busy between two prompts (one Turn's
//: scripted passes, or a server restart over the same store).
const BUSY_LIMIT_MS = 600_000;

/** The runner's next prompt, or its outcome. A control channel that stops
 * answering (the runner crashed and its server exited) fails at once, by
 * name; a runner busy past BUSY_LIMIT_MS fails rather than hang. */
async function next(request: APIRequestContext, after: number) {
  const deadline = Date.now() + BUSY_LIMIT_MS;
  for (;;) {
    let p: Prompt;
    try {
      const resp = await request.get(`${CONTROL}/prompt`);
      if (!resp.ok())
        throw new Error(`HTTP ${resp.status()}: ${await resp.text()}`);
      p = (await resp.json()) as Prompt;
    } catch (err) {
      throw new Error(
        `the runner's control channel failed after prompt ${after} (see the [WebServer] output): ${String(err)}`,
      );
    }
    if (p.done || (!p.busy && (p.seq ?? 0) > after)) return p;
    if (Date.now() > deadline)
      throw new Error(`the runner stayed busy after prompt ${after}`);
    await new Promise((r) => setTimeout(r, 200));
  }
}

async function answer(request: APIRequestContext, p: Prompt, said = "") {
  const resp = await request.post(`${CONTROL}/answer`, {
    data: { seq: p.seq, answer: said },
  });
  expect(resp.ok(), `answer to prompt ${p.seq} (${p.key}) refused`).toBe(true);
}

const sidebar = (page: Page) => page.locator(".rpg-visible-state");
const sheet = (page: Page) => page.getByLabel("Character sheet");
const narration = (page: Page) => page.locator(".transcript-assistant-output");
const panel = (page: Page) =>
  page.getByRole("region", { name: "Pending action" });

async function stories(page: Page) {
  await page.goto("/");
  // The app reopens the last story itself, after its first render.
  const back = page.getByRole("button", { name: "Back to stories" });
  const list = page.getByRole("heading", { name: "Your stories" });
  await expect(back.or(list)).toBeVisible();
  if (await back.isVisible()) await back.click();
}

async function reload(page: Page) {
  await stories(page);
  await page
    .getByRole("button", { name: new RegExp(`^${TITLE} \\(rpg`) })
    .click();
  await expect(page.getByPlaceholder("What do you do?")).toBeVisible();
}

/** A setup message: the GameMaster's answer shows. */
async function say(page: Page, text: string) {
  const count = await narration(page).count();
  await page.getByPlaceholder("What do you do?").fill(text);
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(narration(page)).toHaveCount(count + 1);
}

/** The next POST to *path* (registered before the action that sends it). */
function posted(page: Page, path: RegExp): Promise<Response> {
  const next = page.waitForResponse(
    (r) => r.request().method() === "POST" && path.test(r.url()),
  );
  next.catch(() => undefined); // awaited only when the step needs it
  return next;
}

/** The app's re-read after a Turn or a narration (StoryView
 * ``refreshTranscriptAndVisibleState``): the latest transcript page and the
 * pending interaction, both answered. Registered before the action. The
 * transcript view is capped at 50 Turns, so its length is no signal here. */
function reread(page: Page): Promise<Response[]> {
  const get = (path: RegExp) =>
    page.waitForResponse(
      (r) => r.request().method() === "GET" && path.test(r.url()),
    );
  const both = Promise.all([
    get(/\/turns\?.*latest=true/),
    get(/\/rpg\/pending-interaction$/),
  ]);
  both.catch(() => undefined);
  return both;
}

/** The app is idle again: nothing in flight (the composer is enabled only
 * then, StoryView's ``inFlight``), and no action error shown. */
async function idle(page: Page) {
  await expect(page.getByPlaceholder("What do you do?")).toBeEnabled();
  await expect(page.locator(".action-error")).toHaveCount(0);
  await expect(page.locator(".refresh-error")).toHaveCount(0);
}

async function ok(resp: Response, what: string) {
  expect(resp.ok(), `${what}: HTTP ${resp.status()} ${await resp.text()}`).toBe(
    true,
  );
}

/** A Turn, sent as the player types it. Delivered or refused, the step
 * ends only when the app has re-read the story and is idle again; a
 * transport error shows in the app's alert. The runner checks the outcome
 * server-side. */
async function turn(page: Page, text: string): Promise<string> {
  await idle(page);
  await page.getByPlaceholder("What do you do?").fill(text);
  const sent = posted(page, /\/turns$/);
  const read = reread(page);
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  const resp = await sent;
  if (!resp.ok()) {
    await expect(page.locator(".turn-error")).toBeVisible();
    await expect(page.getByPlaceholder("What do you do?")).toBeEnabled();
    return JSON.stringify({ http_status: resp.status() });
  }
  const body = (await resp.json()) as {
    disposition?: string;
    pipeline_error_summary?: string | null;
  };
  await read;
  await idle(page);
  if (body.disposition === "delivered") return "";
  // Not delivered: the player sees the app's own wording of the refusal,
  // and never the hidden cause the server logs.
  const banner = page.locator(".disposition-banner");
  await expect(banner).toBeVisible();
  if (body.pipeline_error_summary)
    await expect(banner).toContainText(body.pipeline_error_summary);
  await expect(page.getByText(/Redirect Attack/)).toHaveCount(0);
  // Handed to the runner, which proves the refusal in the server records.
  return JSON.stringify({
    disposition: body.disposition,
    pipeline_error_summary: body.pipeline_error_summary ?? null,
  });
}

type Advance = {
  interaction_phase?: string;
  pending_roll?: { display_label: string; display_expression: string } | null;
  pending_decision?: { prompt: string } | null;
};

/** One step of the roll panel, as the terminal would take it. A roll or
 * choice that leaves the action ready is narrated by the app itself
 * (StoryView ``advance``): the step ends only when that narration is
 * delivered and the re-read has landed, so the runner never sees a
 * half-done step. */
async function rollStep(page: Page, hint: string) {
  const box = panel(page);
  await expect(box).toBeVisible();
  await idle(page);
  // Registered before any click: the app resumes as soon as it can.
  const resumed = posted(page, /\/resume$/);
  const read = reread(page);
  let sent: Promise<Response>;
  if (hint.startsWith("faces ")) {
    const faces = hint.slice("faces ".length).split(" | ");
    const inputs = box.getByLabel(/faces rolled$/);
    await expect(inputs).toHaveCount(faces.length);
    for (const [i, f] of faces.entries()) await inputs.nth(i).fill(f);
    sent = posted(page, /\/rpg\/rolls$/);
    await box.getByRole("button", { name: "Submit physical roll" }).click();
  } else if (hint.startsWith("choose ")) {
    sent = posted(page, /\/rpg\/decisions$/);
    await box
      .getByRole("button", { name: hint.slice("choose ".length), exact: true })
      .click();
  } else {
    // Only an action already ready when shown (an earlier narration failed).
    expect(hint).toBe("narrate");
    await box
      .getByRole("button", { name: "Narrate the resolved action" })
      .click();
    sent = Promise.resolve(null as unknown as Response);
  }
  let ready = hint === "narrate";
  const resp = await sent;
  if (resp) {
    await ok(resp, hint);
    const result = (await resp.json()) as Advance;
    ready = result.interaction_phase === "ready_for_narration";
    if (!ready) {
      // The next step of the same action: the panel shows it.
      if (result.pending_roll) {
        const r = result.pending_roll;
        await expect(box).toContainText(
          `Roll needed: ${r.display_label} (${r.display_expression})`,
        );
      } else if (result.pending_decision) {
        await expect(box).toContainText(result.pending_decision.prompt);
      }
    }
  }
  if (ready) {
    const narrated = await resumed;
    await ok(narrated, "narration");
    const body = (await narrated.json()) as { disposition?: string };
    expect(body.disposition, "narration disposition").toBe("delivered");
    await read;
    await expect(box).toHaveCount(0);
  }
  await idle(page);
}

test("M2 Owner route plays through the built app", async ({
  page,
  request,
}) => {
  let seq = 0;
  let turns = 0;
  let steps = 0;
  let reloads = 0;
  let seenBefore: string | undefined;
  for (;;) {
    const p = await next(request, seq);
    if (p.done) {
      const log = (p.log ?? []).join("\n");
      const results = p.results ?? [];
      expect(p.crashed, "the runner crashed").toBeUndefined();
      // Exactly zero failed (false), unchecked (null) or blocked: the runner
      // verified every default this test entered (ledger read).
      expect(
        results.filter(([, ok]) => ok !== true),
        log,
      ).toEqual([]);
      expect(p.blocked ?? [], log).toEqual([]);
      expect(results.length, log).toBeGreaterThanOrEqual(102);
      // Each player action's entries were read back from the ledger.
      expect(
        results.filter(([label]) => /the app entered each default/.test(label))
          .length,
        log,
      ).toBeGreaterThan(20);
      expect(turns, log).toBeGreaterThan(20);
      expect(steps, log).toBeGreaterThan(20);
      expect(reloads).toBe(1);
      break;
    }
    seq = p.seq as number;
    const q = p.question ?? "";
    const key = p.key ?? "";
    if (/Reload the app/.test(q)) {
      reloads += 1;
      // What the player saw last, before the server restarted.
      seenBefore = (await sidebar(page).textContent()) ?? "";
      await reload(page);
    }
    if (key.startsWith("browser-roll-")) {
      steps += 1;
      const hint = /\(the terminal's default: (.*)\)$/.exec(q)?.[1];
      expect(hint, q).toBeTruthy();
      await rollStep(page, hint!);
      await answer(request, p);
      continue;
    }
    switch (key) {
      case "browser-create":
        await stories(page);
        await page.getByPlaceholder("Title").fill(TITLE);
        await page.getByRole("combobox", { name: "Mode" }).selectOption("rpg");
        await page.getByPlaceholder("Character name").fill("Brakka");
        await page.getByRole("button", { name: "Create" }).click();
        await expect(
          page.getByRole("heading", { name: "RPG setup" }),
        ).toBeVisible();
        break;
      case "browser-setup": {
        const said = /\(say: (.*)\)$/.exec(q)?.[1];
        expect(said, q).toBeTruthy();
        await say(page, said!);
        break;
      }
      case "browser-confirm-world":
        await page.getByRole("button", { name: "Confirm world" }).click();
        await expect(page.getByTestId("rpg-setup-phase")).toContainText(
          "character",
        );
        await page
          .getByRole("button", { name: "Use this Rules Package" })
          .click();
        await expect(page.getByText("Selected.")).toBeVisible();
        break;
      case "browser-accept":
        await expect(page.getByLabel("Outstanding problems")).toHaveCount(0);
        await page.getByRole("button", { name: "Accept character" }).click();
        await expect(page.getByTestId("rpg-setup-phase")).toContainText(
          "play configuration",
        );
        break;
      case "browser-configure":
        await page.getByLabel("Session type").selectOption("campaign");
        await page.getByLabel("Tone").selectOption("gritty");
        await page.getByLabel("Dice handling").selectOption("player_rolls");
        await page.getByLabel(/GM cheating/).uncheck();
        await page.getByLabel("Content boundaries").fill("no gore");
        await page.getByRole("button", { name: "Save configuration" }).click();
        await expect(
          page.getByText(/Ask the GM below to summarize/),
        ).toBeVisible();
        break;
      case "browser-complete":
        await page.getByRole("button", { name: "Complete setup" }).click();
        await expect(page.getByTestId("rpg-setup-phase")).toHaveCount(0);
        await expect(sidebar(page)).toContainText("Brakka");
        await expect(sidebar(page)).toContainText("HP 12 / 12");
        break;
      case "browser-level-up": {
        const offer = sheet(page).getByRole("group", {
          name: "Fighter level 2",
        });
        await offer.getByLabel("Fixed value").check();
        // The app's own preview: confirm false, maximum 12 -> 20, no die.
        const previewed = posted(page, /\/rpg\/sheet\/advance$/);
        await offer
          .getByRole("button", { name: "Review Fighter level 2" })
          .click();
        const preview = await previewed;
        await ok(preview, "level-up preview");
        expect(JSON.parse(preview.request().postData() ?? "{}").confirm).toBe(
          false,
        );
        const gain = (
          (await preview.json()) as {
            level_gain?: { maximum_from: number; maximum_to: number | null };
          }
        ).level_gain;
        expect(gain?.maximum_from).toBe(12);
        expect(gain?.maximum_to).toBe(20);
        await expect(sheet(page)).toContainText(
          "Hit Point maximum: 12 becomes 20.",
        );
        const confirmed = posted(page, /\/rpg\/sheet\/advance$/);
        await sheet(page)
          .getByRole("button", { name: "Confirm level" })
          .click();
        await ok(await confirmed, "level-up confirm");
        await expect(sheet(page)).toContainText("Level 2, 315 Experience");
        await expect(sidebar(page)).toContainText("/ 20");
        await idle(page);
        break;
      }
      case "browser-reload":
        // After the restart: the same hero at level 2, and the sidebar the
        // player saw before it, word for word.
        await expect(sidebar(page)).toContainText("Brakka");
        await expect(sheet(page)).toContainText("Level 2, 315 Experience");
        expect(seenBefore, "the sidebar before the restart").toBeTruthy();
        await expect(sidebar(page)).toHaveText(seenBefore!);
        await idle(page);
        break;
      default:
        if (key.startsWith("browser-")) {
          // A Turn; a re-ask means it never reached the GameMaster.
          const said = /send: (.*) \(press Enter here after\)$/.exec(q)?.[1];
          expect(said, `unhandled browser prompt ${key}: ${q}`).toBeTruthy();
          turns += 1;
          // SR1: Brakka's Hit Point Dice (the default d10 face, 10) took him
          // from 8 back to 12 before Oska rests.
          if (key === "browser-oska-rest")
            await expect(sidebar(page)).toContainText("HP 12 / 12");
          const outcome = await turn(page, said!);
          // LR1: full Hit Points, shown to the player.
          if (key === "browser-long-rest-end")
            await expect(sidebar(page)).toContainText("HP 12 / 12");
          await answer(request, p, outcome);
          continue;
        }
        // Terminal prompts (backend dice, the GameMaster's choices): defaults.
        break;
    }
    await answer(request, p);
  }
});
