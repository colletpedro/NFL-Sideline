// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import indexJson from "../../../public/data/models/index.json";
import wpJson from "../../../public/data/models/wp_pregame.json";
import ratingsJson from "../../../public/data/models/ratings.json";
import epJson from "../../../public/data/models/ep.json";
import { gameDate, intervalVerdict, modelSideWon, ModelHubClient, ModelHubError, pct, signed } from "../../services/modelHub";
import { ModelDetailPage, ModelsOverview } from "./pages";

const FILES: Record<string, unknown> = {
  "/data/models/index.json": indexJson,
  "/data/models/wp_pregame.json": wpJson,
  "/data/models/ratings.json": ratingsJson,
  "/data/models/ep.json": epJson,
};

function stubFetch(files: Record<string, unknown> = FILES) {
  return vi.fn(async (url: string, init?: RequestInit) => {
    expect(init?.method).toBe("GET");
    const body = files[url];
    return { ok: body !== undefined, status: body === undefined ? 404 : 200, json: async () => body } as Response;
  });
}

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.spyOn(console, "warn").mockImplementation(() => {}); // Recharts: jsdom has no layout
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function render(path: string, client: ModelHubClient) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/models" element={<ModelsOverview client={client} />} />
          <Route path="/models/:key" element={<ModelDetailPage client={client} />} />
        </Routes>
      </MemoryRouter>,
    );
  });
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

describe("model hub client", () => {
  it("reads only static GET files under /data/models and caches them", async () => {
    const fetchImpl = stubFetch();
    const client = new ModelHubClient(fetchImpl as unknown as typeof fetch);
    await client.getIndex();
    await client.getIndex();
    await client.getModel("ep");
    expect(fetchImpl.mock.calls.map((c) => c[0])).toEqual(["/data/models/index.json", "/data/models/ep.json"]);
  });

  it("rejects files from another contract or schema version, and retries after a failure", async () => {
    const bad = { ...indexJson, schemaVersion: 2 };
    const fetchImpl = stubFetch({ "/data/models/index.json": bad });
    const client = new ModelHubClient(fetchImpl as unknown as typeof fetch);
    await expect(client.getIndex()).rejects.toBeInstanceOf(ModelHubError);
    await expect(client.getIndex()).rejects.toBeInstanceOf(ModelHubError);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("formats numbers without inventing values", () => {
    expect(pct(null)).toBe("—");
    expect(pct(0.6)).toBe("60%");
    expect(signed(-1.25, 1)).toBe("−1.3");
    expect(signed(2, 1)).toBe("+2.0");
    expect(intervalVerdict({ diff: -0.1, lo: -0.2, hi: 0.1, resamples: 1, clusters: 1 })).toBe("unclear");
    expect(intervalVerdict({ diff: -0.1, lo: -0.2, hi: -0.01, resamples: 1, clusters: 1 })).toBe("better");
    expect(intervalVerdict({ diff: 0.1, lo: 0.01, hi: 0.2, resamples: 1, clusters: 1 })).toBe("worse");
    expect(intervalVerdict(null)).toBeNull();
    expect(modelSideWon(0.501, true)).toBeNull();
    expect(modelSideWon(0.6, false)).toBe(false);
    expect(modelSideWon(0.4, false)).toBe(true);
  });

  it("dates finished games in US Eastern time, so Monday night stays Monday", () => {
    expect(gameDate("2026-12-01T01:15:00Z")).toBe("Nov 30");
  });
});

describe("models overview", () => {
  it("shows the three models with their prospective numbers and the market notice", async () => {
    await render("/models", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    for (const m of indexJson.models) {
      expect(text).toContain(m.name);
      expect(host.querySelector(`a[href="/models/${m.key}"]`)).not.toBeNull();
    }
    expect(text).toContain(`Week ${indexJson.dataThrough.week}`);
    expect(text).toContain(wpJson.marketNotice);
    const upcoming = wpJson.upcoming?.games ?? [];
    expect(host.querySelectorAll(".mh-wp-row")).toHaveLength(upcoming.length);
    expect(host.querySelectorAll(".mh-gap-flag")).toHaveLength(upcoming.filter((g) => g.largeGap).length);
  });

  it("never calls the model-market gap an edge or value outside the notice", async () => {
    await render("/models", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = (host.textContent ?? "").split(wpJson.marketNotice).join("").toLowerCase();
    expect(text).not.toMatch(/\bedge\b|value bet|best bet|\block\b/);
  });

  it("shows a retryable error when the data cannot be loaded", async () => {
    await render("/models", new ModelHubClient(stubFetch({}) as unknown as typeof fetch));
    expect(host.querySelector('[role="alert"]')?.textContent).toContain("temporarily unavailable");
  });
});

describe("model detail", () => {
  it.each(["wp_pregame", "ratings", "ep"])("never calls the gap an edge on %s", async (key) => {
    await render(`/models/${key}`, new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = (host.textContent ?? "").split(wpJson.marketNotice).join("").toLowerCase();
    expect(text.length).toBeGreaterThan(500);
    expect(text).not.toMatch(/\bedge\b|value bet|best bet|\block\b/);
  });

  it("shows a game without a valid market as such, with no gap and no flag", async () => {
    const game = { ...wpJson.upcoming!.games[0], pHomeMarket: null, modelMinusMarketPp: null, largeGap: false };
    const wp = { ...wpJson, upcoming: { ...wpJson.upcoming!, games: [game] } };
    await render("/models/wp_pregame",
      new ModelHubClient(stubFetch({ ...FILES, "/data/models/wp_pregame.json": wp }) as unknown as typeof fetch));
    const row = host.querySelector("#next-week .mh-wp-row");
    expect(row?.textContent).toContain("No valid market");
    expect(row?.querySelector(".mh-gap-flag")).toBeNull();
    expect(row?.querySelectorAll(".mh-chance-bar")).toHaveLength(1);
  });

  it("names both teams and shows the model-market gap in pp and in spread points", async () => {
    await render("/models/wp_pregame", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    const game = wpJson.upcoming!.games.find((g) => g.pHomeMarket !== null && g.pHomeModel !== null)!;
    const row = [...host.querySelectorAll("#next-week .mh-wp-row")].find((r) =>
      r.getAttribute("aria-label")?.startsWith(`${game.away} `) && r.getAttribute("aria-label")?.includes(` ${game.home}.`))!;
    const mHome = Math.round(game.pHomeModel! * 100);
    const kHome = Math.round(game.pHomeMarket! * 100);
    const label = row.getAttribute("aria-label") ?? "";
    expect(label).toContain(`model: ${game.away} ${100 - mHome}%, ${game.home} ${mHome}%`);
    expect(label).toContain(`market: ${game.away} ${100 - kHome}%, ${game.home} ${kHome}%`);
    const text = row.textContent ?? "";
    const diff = mHome - kHome;
    expect(text).toContain(diff === 0 ? "Same" : `+${Math.abs(diff)} pp ${diff > 0 ? game.home : game.away}`);
    const r = ratingsJson.upcoming!.games.find((g) => g.gameId === game.gameId);
    if (r && r.predMargin !== null && r.spread !== null) {
      const d = Math.round((r.predMargin - r.spread) * 10) / 10;
      expect(text).toContain(d === 0 ? "Same" : `+${Math.abs(d).toFixed(1)} pts ${d > 0 ? game.home : game.away}`);
      expect(text).toContain("ratings model");
    }
    expect(text).not.toMatch(/That is \d+ points? more/);
  });

  it("renders the win-probability model with prospective games and the backtest table", async () => {
    await render("/models/wp_pregame", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(text).toContain(wpJson.question);
    expect(text).toContain(wpJson.backtest.selectionRule);
    expect(host.querySelectorAll(".mh-table tbody tr")).toHaveLength(wpJson.backtest.rows.length);
    expect(host.querySelector("tr.selected")?.textContent).toContain(wpJson.champion.algorithm);
    const games = wpJson.prospective.games.length + (wpJson.upcoming?.games.length ?? 0);
    expect(host.querySelectorAll(".mh-wp-row")).toHaveLength(games);
  });

  it("renders the power ranking for every team", async () => {
    await render("/models/ratings", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    expect(host.querySelectorAll(".mh-rank-row")).toHaveLength(ratingsJson.ranking.teams.length);
    expect(host.querySelector(".mh-rank-row")?.textContent).toContain(ratingsJson.ranking.teams[0].team);
  });

  it("renders expected points with the reference model", async () => {
    await render("/models/ep", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(text).toContain("What a first down is worth");
    expect(text).toContain(`${epJson.prospective.n.toLocaleString("en-US")} plays`);
  });

  it("answers unknown models without fetching", async () => {
    const fetchImpl = stubFetch();
    await render("/models/nope", new ModelHubClient(fetchImpl as unknown as typeof fetch));
    expect(host.textContent).toContain("No model with that name");
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});
