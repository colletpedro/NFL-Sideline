// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FourthDownPanel from "./FourthDownPanel";
import { fourthTotals, ModelHubClient, playClock, type FourthGames, type FourthPlay } from "../services/modelHub";
import type { Team } from "../services/types";

const team = (teamAbbr: string): Team => ({ teamAbbr, teamName: teamAbbr } as unknown as Team);

function play(over: Partial<FourthPlay>): FourthPlay {
  return {
    quarter: 2, clock: 2052, team: "BUF", toGo: 2, yardsToGoal: 38, chosen: "punt", recommended: "go",
    go: 0.9, fg: null, punt: 0.1, pConvert: 0.55, pointsLeft: 0.8, close: false, late: false, converted: null,
    ...over,
  };
}

const FILE: FourthGames = {
  contract: "model-hub", schemaVersion: 1, generatedAt: "2026-12-07T00:00:00Z",
  dataThrough: { season: 2026, week: 12, lastGameUtc: "2026-12-01T01:15:00Z" }, buildSha256: "abc", season: 2026, throughWeek: 12,
  games: {
    "2026_12_KC_BUF": [
      play({}),
      play({ chosen: "go", recommended: "go", converted: true, pointsLeft: 0, clock: 1500, quarter: 3 }),
      play({ team: "KC", chosen: "fg", recommended: "punt", close: true, pointsLeft: 0.3, go: null, fg: 0.5, punt: 0.8 }),
      play({ team: "KC", quarter: 4, clock: 200, late: true, chosen: "punt", recommended: "go", pointsLeft: 2.5 }),
    ],
  },
};

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

const INDEX = { contract: "model-hub", schemaVersion: 1, fourthGamesSeasons: [2026], models: [] };

/** Serves index.json (listing 2026) and fourth_games/2026.json with the given status and body. */
function stub(status: number, body: unknown, index: unknown = INDEX) {
  return vi.fn(async (url: RequestInfo | URL) => {
    const isIndex = String(url).endsWith("/index.json");
    const [code, json] = isIndex ? [200, index] : [status, body];
    return { ok: code === 200, status: code, json: async () => json } as Response;
  });
}

async function renderPanel(fetchImpl: typeof fetch, gameId = "2026_12_KC_BUF") {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <FourthDownPanel gameId={gameId} awayTeam={team("KC")} homeTeam={team("BUF")} client={new ModelHubClient(fetchImpl)} />
      </MemoryRouter>,
    );
  });
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

describe("FourthDownPanel", () => {
  it("shows the fourth downs of a game in the file, with team totals that skip the late game", async () => {
    await renderPanel(stub(200, FILE));
    const text = host.textContent ?? "";
    expect(host.querySelector('section[aria-label="Fourth-down decisions"]')).not.toBeNull();
    expect(text).toContain("Q2 4:12 · 4th & 2 at Opp 38");
    expect(text).toMatch(/KC2 fourth downs · went for it 0 · 0\.3 pts left on the table \(1 late-game play not counted\)/);
    expect(text).toMatch(/BUF2 fourth downs · went for it 1 · 0\.8 pts left on the table/);
    expect(text).toContain("close call");
    expect(text).toContain("converted");
    expect(text).toContain("Late game: EP doesn't account for the score");
    expect(host.querySelectorAll(".fdp-play")).toHaveLength(4);
    expect(host.querySelector("a")?.getAttribute("href")).toBe("/models/fourth");
  });

  it("renders nothing when the game is not in the file", async () => {
    await renderPanel(stub(200, FILE), "2026_13_DAL_NYG");
    expect(host.innerHTML).toBe("");
  });

  it("loads only the season of the game, and only when the index lists it", async () => {
    const fetchImpl = stub(200, FILE);
    await renderPanel(fetchImpl);
    expect(fetchImpl.mock.calls.map((c) => String(c[0]))).toEqual(["/data/models/index.json", "/data/models/fourth_games/2026.json"]);

    const other = stub(200, FILE);
    await renderPanel(other, "2025_12_KC_BUF");
    expect(host.innerHTML).toBe("");
    expect(other.mock.calls.map((c) => String(c[0]))).toEqual(["/data/models/index.json"]);

    const old = stub(200, FILE, { ...INDEX, fourthGamesSeasons: undefined });
    await renderPanel(old);
    expect(host.innerHTML).toBe("");
    expect(old).toHaveBeenCalledTimes(1);
  });

  it("renders nothing when the file cannot be loaded or has another contract", async () => {
    await renderPanel(stub(404, null));
    expect(host.innerHTML).toBe("");
    await renderPanel(stub(200, { ...FILE, schemaVersion: 2 }));
    expect(host.innerHTML).toBe("");
  });

  it("never uses judgmental words", async () => {
    await renderPanel(stub(200, FILE));
    expect(host.textContent).not.toMatch(/\b(wrong|mistakes?|edge|value bet|blunder|bad)\b/i);
  });
});

describe("helpers", () => {
  it("totals leave out late plays and null points", () => {
    const t = fourthTotals([play({ pointsLeft: 1.2 }), play({ pointsLeft: null, chosen: "go" }), play({ late: true, pointsLeft: 3 })]);
    expect(t).toEqual({ fourthDowns: 2, wentForIt: 1, pointsLeft: 1.2, lateGame: 1 });
  });

  it("converts game seconds to quarter clock", () => {
    expect(playClock(1, 3600)).toBe("Q1 15:00");
    expect(playClock(2, 1800 + 252)).toBe("Q2 4:12");
    expect(playClock(4, 200)).toBe("Q4 3:20");
    expect(playClock(5, 450)).toBe("OT 7:30");
  });
});
