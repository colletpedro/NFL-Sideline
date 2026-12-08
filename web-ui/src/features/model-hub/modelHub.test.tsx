// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import indexJson from "../../../public/data/models/index.json";
import wpJson from "../../../public/data/models/wp_pregame.json";
import ratingsJson from "../../../public/data/models/ratings.json";
import epJson from "../../../public/data/models/ep.json";
import fgJson from "../../../public/data/models/fg.json";
import fourthJson from "../../../public/data/models/fourth.json";
import ingameJson from "../../../public/data/models/wp_ingame.json";
import {
  fieldSpot, gameDate, type HubIndex, intervalVerdict, kickersBeforeWeek, modelSideWon, ModelHubClient, ModelHubError, pct, signed, type FgKickers,
} from "../../services/modelHub";
import KickerComparison from "../../components/KickerComparison";
import { ModelDetailPage, ModelsOverview } from "./pages";
import { freezeStory, freezeSummary, modelsTitle } from "./freeze";

const FILES: Record<string, unknown> = {
  "/data/models/index.json": indexJson,
  "/data/models/wp_pregame.json": wpJson,
  "/data/models/ratings.json": ratingsJson,
  "/data/models/ep.json": epJson,
  "/data/models/fg.json": fgJson,
  "/data/models/fourth.json": fourthJson,
  "/data/models/wp_ingame.json": ingameJson,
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
  it("shows the six models with their prospective numbers and the market notice", async () => {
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
  it.each(["wp_pregame", "ratings", "ep", "fg", "fourth", "wp_ingame"])("never calls the gap an edge on %s", async (key) => {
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

  it("renders expected field goal with every kicker, its own freeze and the nflverse reference", async () => {
    await render("/models/fg", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(text).toContain("Field goals over expected");
    expect(host.querySelectorAll(".fg-kickers tbody tr")).toHaveLength(fgJson.kickers.rows.length);
    expect(host.querySelectorAll(".fg-signal.below")).toHaveLength(fgJson.kickers.rows.filter((r) => r.signal === "below").length);
    expect(text).toContain("Next to nflverse's own field goal model");
    expect(text).toContain("before week 13");
  });

  it("renders fourth-down decisions: the map, the reality check, teams and the biggest calls", async () => {
    await render("/models/fourth", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(host.querySelectorAll(".fd-cell")).toHaveLength(fourthJson.map.cells.length);
    const close = fourthJson.map.cells.filter((c) => c.margin !== null && c.margin < fourthJson.map.closeMargin);
    expect(host.querySelectorAll(".fd-cell.close")).toHaveLength(close.length);
    expect(host.querySelectorAll(".fd-teams tbody tr")).toHaveLength(fourthJson.teams.rows.length);
    expect(host.querySelectorAll(".fd-calls tbody tr")).toHaveLength(fourthJson.calls.rows.length);
    expect(text).toContain("Checked against what happened");
    expect(text).toContain("before week 15");
    expect(text.toLowerCase()).not.toMatch(/\bwrong\b|mistake/);
  });

  it("renders in-game win probability with the honest headline, every band and every alert", async () => {
    await render("/models/wp_ingame", new ModelHubClient(stubFetch() as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(text).toContain("Ahead of nflverse's wp, behind its vegas_wp");
    expect(text).not.toMatch(/beats? nflverse(?!['’]s wp)/i);
    expect(host.querySelectorAll(".ig-compare tbody tr")).toHaveLength(ingameJson.backtest.comparisons.rows.length);
    expect(host.querySelectorAll(".ig-bands tbody tr")).toHaveLength(ingameJson.bands.rows.length);
    expect(host.querySelectorAll(".ig-bands svg.ig-forest")).toHaveLength(2 * ingameJson.bands.rows.length);
    expect(host.querySelectorAll(".ig-alerts tbody tr")).toHaveLength(ingameJson.calibrationByBand.alerts.length);
    expect(host.querySelectorAll(".ig-compare .ig-read.worse")).toHaveLength(1);
    expect(host.querySelector("#example")?.textContent).toContain(ingameJson.example!.home);
    expect(text).toContain("before week 16");
    expect(text).toContain("Frozen ahead of week 16");
    expect(text).toContain(ingameJson.limitations[1]);
    expect(host.querySelector("tr.selected")?.textContent).toContain(ingameJson.champion.algorithm);
  });

  it("names field position from the offense's side", () => {
    expect(fieldSpot(75)).toBe("Own 25");
    expect(fieldSpot(50)).toBe("Midfield");
    expect(fieldSpot(30)).toBe("Opp 30");
  });

  it("answers models missing from the index without fetching any model file", async () => {
    const fetchImpl = stubFetch();
    await render("/models/nope", new ModelHubClient(fetchImpl as unknown as typeof fetch));
    expect(host.textContent).toContain("No model with that name");
    expect(fetchImpl.mock.calls.map((c) => c[0])).toEqual(["/data/models/index.json"]);
  });
});

const KICKERS: FgKickers = {
  season: 2026, throughWeek: 12, minSignalAttempts: 10, interval: "90%", rows: [],
  byTeam: {
    LA: [{ kickerId: "r", kicker: "R.Ram", byWeek: [
      { throughWeek: 2, attempts: 3, made: 3, expected: 2.5, fgoe: 0.5, fgoeLow90: -0.6, fgoeHigh90: 1.6, signal: "few_kicks" },
    ] }],
    KC: [
      { kickerId: "k1", kicker: "H.Butker", byWeek: [
        { throughWeek: 2, attempts: 6, made: 5, expected: 5.3, fgoe: -0.3, fgoeLow90: -1.6, fgoeHigh90: 0.9, signal: "few_kicks" },
        { throughWeek: 12, attempts: 23, made: 15, expected: 18.5, fgoe: -3.5, fgoeLow90: -6.5, fgoeHigh90: -0.5, signal: "below" },
      ] },
      { kickerId: "k2", kicker: "Late.Signing", byWeek: [
        { throughWeek: 10, attempts: 2, made: 2, expected: 1.7, fgoe: 0.3, fgoeLow90: -0.6, fgoeHigh90: 1.2, signal: "few_kicks" },
      ] },
    ],
  },
};

describe("kickers before a game week", () => {
  it("uses only weeks strictly before the game and nothing from another season", () => {
    expect(kickersBeforeWeek(KICKERS, "KC", 2026, 1)).toEqual([]);
    expect(kickersBeforeWeek(KICKERS, "KC", 2026, 3).map((k) => [k.kicker, k.attempts])).toEqual([["H.Butker", 6]]);
    expect(kickersBeforeWeek(KICKERS, "KC", 2026, 12).map((k) => [k.kicker, k.throughWeek])).toEqual([["H.Butker", 2], ["Late.Signing", 10]]);
    expect(kickersBeforeWeek(KICKERS, "KC", 2026, 13)[0].signal).toBe("below");
    expect(kickersBeforeWeek(KICKERS, "KC", 2025, 13)).toEqual([]);
    expect(kickersBeforeWeek(KICKERS, "LAR", 2026, 5)).toHaveLength(1);
  });

  it("matches the published file", () => {
    const team = Object.keys(fgJson.kickers.byTeam)[0];
    const lines = kickersBeforeWeek(fgJson.kickers as FgKickers, team, fgJson.kickers.season, 99);
    expect(lines.length).toBe((fgJson.kickers.byTeam as FgKickers["byTeam"])[team].length);
  });
});

describe("matchup kicker panel", () => {
  const team = (abbr: string) => ({ teamAbbr: abbr }) as never;
  async function renderPanel(files: Record<string, unknown>, week: number, season = 2026) {
    const fg = { ...fgJson, kickers: KICKERS };
    const client = new ModelHubClient(stubFetch({ ...files, ...(files.fg ? { "/data/models/fg.json": fg } : {}) }) as unknown as typeof fetch);
    await act(async () => {
      root.render(
        <MemoryRouter>
          <KickerComparison awayTeam={team("LA")} homeTeam={team("KC")} season={season} week={week} client={client} />
        </MemoryRouter>,
      );
    });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0));
    });
  }

  it("shows both teams' kickers as of the week before the game", async () => {
    await renderPanel({ fg: true }, 13);
    expect(host.querySelectorAll(".kick-row")).toHaveLength(3);
    expect(host.textContent).toContain("Through week 12");
    expect(host.querySelector(".kick-val.below")?.textContent).toContain("Below expected");
  });

  it("does not show kicks from the game week or later", async () => {
    await renderPanel({ fg: true }, 3);
    expect(host.textContent).toContain("5/6 made");
    expect(host.textContent).not.toContain("15/23");
    expect(host.textContent).not.toContain("Late.Signing");
  });

  it("hides itself when the model file is missing or from another season", async () => {
    await renderPanel({}, 13);
    expect(host.querySelector(".kickers")).toBeNull();
    await renderPanel({ fg: true }, 13, 2025);
    expect(host.querySelector(".kickers")).toBeNull();
  });
});

// A seventh model the site has never heard of: it must still get a card and a generic page.
const NEW_ENTRY = {
  key: "xg", name: "Expected goals", question: "How many goals?", champion: epJson.champion,
  cutoffUtc: "2027-01-08T00:00:00Z", frozenBeforeWeek: 18, metricUnit: "log loss", digits: 3,
  pairedInterval: epJson.prospective.vsNflverse,
  headline: { metric: "logLoss", label: "Log loss since the freeze", value: 0.5, reference: { label: "Reference", value: 0.6 },
    n: 7, unit: "shots", lowerIsBetter: true },
};
const NEW_DETAIL = {
  contract: "model-hub", schemaVersion: 1, generatedAt: indexJson.generatedAt, dataThrough: indexJson.dataThrough,
  buildSha256: indexJson.buildSha256, key: "xg", name: NEW_ENTRY.name, question: NEW_ENTRY.question, summary: "Counts goals.",
  target: "goal", champion: epJson.champion, backtest: epJson.backtest, limitations: ["Only a test."],
  prospective: { cutoffUtc: NEW_ENTRY.cutoffUtc, unit: "shots", n: 7, metrics: {}, references: {}, weekly: [], note: "Seven shots so far.",
    vsNflverse: epJson.prospective.vsNflverse },
};
const SEVEN = { ...indexJson, models: [...indexJson.models, NEW_ENTRY] };

describe("a model the site does not know", () => {
  it("overview builds cards from the index alone, without fetching any model file for them", async () => {
    const fetchImpl = stubFetch({ ...FILES, "/data/models/index.json": SEVEN, "/data/models/xg.json": NEW_DETAIL });
    await render("/models", new ModelHubClient(fetchImpl as unknown as typeof fetch));
    const urls = fetchImpl.mock.calls.map((c) => c[0]);
    expect(urls).toContain("/data/models/index.json");
    for (const k of ["ep", "fg", "fourth", "wp_ingame", "xg"]) expect(urls).not.toContain(`/data/models/${k}.json`);
    const numbers = [...host.querySelectorAll(".mh-card-n")].map((e) => e.textContent);
    expect(numbers).toEqual(["01", "02", "03", "04", "05", "06", "07"]);
    expect(host.querySelector('a[href="/models/xg"]')?.textContent).toContain("Expected goals");
    expect(host.querySelector(".mh-title")?.textContent).toBe("Seven models, frozen before kickoff and graded every week since.");
  });

  it("renders the generic page with what every model has", async () => {
    const fetchImpl = stubFetch({ ...FILES, "/data/models/index.json": SEVEN, "/data/models/xg.json": NEW_DETAIL });
    await render("/models/xg", new ModelHubClient(fetchImpl as unknown as typeof fetch));
    const text = host.textContent ?? "";
    expect(host.querySelector('[role="alert"]')).toBeNull();
    expect(text).toContain("Model 07 · Expected goals");
    expect(text).toContain("Only a test.");
    expect(text).toContain("Seven shots so far.");
    expect(text).toContain("How the champion was chosen");
  });

  it("copes with an index that lacks the new optional fields", async () => {
    const bare = { ...NEW_ENTRY } as Record<string, unknown>;
    for (const k of ["pairedInterval", "metricUnit", "digits", "frozenBeforeWeek"]) delete bare[k];
    const index = { ...indexJson, models: [...indexJson.models, bare] };
    await render("/models", new ModelHubClient(stubFetch({ ...FILES, "/data/models/index.json": index }) as unknown as typeof fetch));
    expect(host.querySelectorAll(".mh-card")).toHaveLength(7);
    expect(host.textContent).toContain("No comparable games yet");
  });

  it("keeps the overview when a model file fails", async () => {
    const files = { ...FILES };
    delete files["/data/models/ratings.json"];
    await render("/models", new ModelHubClient(stubFetch(files) as unknown as typeof fetch));
    expect(host.querySelector('[role="alert"]')).toBeNull();
    expect(host.querySelectorAll(".mh-card")).toHaveLength(6);
  });
});

describe("freeze copy from the index", () => {
  it("counts the models and tells the freeze story as before", () => {
    expect(modelsTitle(6)).toBe("Six models, frozen before kickoff and graded every week since.");
    expect(modelsTitle(13)).toBe("13 models, frozen before kickoff and graded every week since.");
    expect(freezeStory(indexJson as unknown as HubIndex)).toBe(
      "On Nov 25 the first three champions were frozen; expected field goal joined later and was frozen before week 13, "
      + "fourth-down decisions before week 15 and in-game win probability before week 16.");
    const label = (m: { key: string; name: string }) => ({ fg: "FG", fourth: "4th down" })[m.key as "fg"] ?? m.name.toLowerCase();
    expect(freezeSummary(indexJson as unknown as HubIndex, label)).toBe(
      "Nov 25, before week 12 (FG: week 13; 4th down: week 15; in-game win probability: week 16)");
  });

  it("groups a new model by its week and names it", () => {
    const index = SEVEN as unknown as HubIndex;
    expect(freezeStory(index)).toContain("in-game win probability before week 16 and expected goals before week 18.");
    expect(freezeSummary(index, (m) => m.name.toLowerCase())).toContain("expected goals: week 18)");
    const same = { ...SEVEN, models: [...SEVEN.models.slice(0, 5), { ...NEW_ENTRY, frozenBeforeWeek: 15 }] } as unknown as HubIndex;
    expect(freezeStory(same)).toContain("fourth-down decisions and expected goals before week 15");
  });
});
