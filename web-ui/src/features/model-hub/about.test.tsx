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
import { ModelHubClient, type GenericDetail } from "../../services/modelHub";
import { ModelLabAbout } from "./about";
import { REPO, backtestFigures } from "./aboutData";
import { ModelsOverview } from "./pages";

const FILES: Record<string, unknown> = {
  "/data/models/index.json": indexJson,
  "/data/models/wp_pregame.json": wpJson,
  "/data/models/ratings.json": ratingsJson,
  "/data/models/ep.json": epJson,
  "/data/models/fg.json": fgJson,
  "/data/models/fourth.json": fourthJson,
  "/data/models/wp_ingame.json": ingameJson,
};

const clientFor = (files: Record<string, unknown>) =>
  new ModelHubClient((async (url: string) => {
    const body = files[url];
    return { ok: body !== undefined, status: body === undefined ? 404 : 200, json: async () => body } as Response;
  }) as unknown as typeof fetch);

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.spyOn(console, "warn").mockImplementation(() => {});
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

async function renderAt(path: string, client: ModelHubClient) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/models" element={<ModelsOverview client={client} />} />
          <Route path="/models/about" element={<ModelLabAbout client={client} />} />
          <Route path="/models/:key" element={<div>detail</div>} />
        </Routes>
      </MemoryRouter>,
    );
  });
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

describe("model lab about page", () => {
  it("reads its headline numbers from the published data", async () => {
    await renderAt("/models/about", clientFor(FILES));
    expect(host.querySelector("h1")?.textContent).toMatch(/model lab/i);
    const strip = host.querySelector('dl[aria-label^="Verifiable"]')!.textContent!;
    expect(strip).toContain(String(indexJson.models.length));
    expect(strip).toContain(`${wpJson.backtest.testSeasons[0]}–${wpJson.backtest.testSeasons[1]}`);
    expect(strip).toContain(String(wpJson.backtest.splits));
    const wpSel = wpJson.backtest.rows.find((r) => r.selected)!;
    expect(strip).toContain(wpSel.n.toLocaleString("en-US"));
    const epSel = epJson.backtest.rows.find((r) => r.selected)!;
    expect(strip).toContain(epSel.n.toLocaleString("en-US"));
    // Figures that are not in the data are labelled with their date.
    const quiet = host.querySelector('dl[aria-label^="Figures from the written case study"]')!.textContent!;
    expect(quiet).toContain("274");
    expect(quiet).toMatch(/as of Dec 7, 2026/);
  });

  it("links every model, the code and the evidence documents", async () => {
    await renderAt("/models/about", clientFor(FILES));
    const hrefs = [...host.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    for (const m of indexJson.models) expect(hrefs).toContain(`/models/${m.key}`);
    for (const path of [
      "tree/main/research/model_hub",
      "tree/main/docs/plans/model-hub-v1/cards",
      "blob/main/docs/model-hub-contract.md",
      "blob/main/docs/runbooks/model-hub-weekly.md",
    ]) expect(hrefs).toContain(`${REPO}/${path}`);
    const ext = host.querySelector(`a[href="${REPO}"]`)!;
    expect(ext.getAttribute("rel")).toContain("noopener");
  });

  it("has one h1, ordered sections, an accessible diagram and scoped tables", async () => {
    await renderAt("/models/about", clientFor(FILES));
    expect(host.querySelectorAll("h1")).toHaveLength(1);
    expect(host.querySelector('ol[aria-label^="Pipeline"]')!.querySelectorAll("li")).toHaveLength(8);
    for (const th of host.querySelectorAll("tbody th")) expect(th.getAttribute("scope")).toBe("row");
    expect(host.querySelectorAll("table caption").length).toBe(host.querySelectorAll("table").length);
    expect(host.textContent).toContain("Where the models win, and where they do not");
  });

  it("shows no graded numbers for a model without graded games, and survives a missing detail file", async () => {
    const files = { ...FILES };
    delete files["/data/models/ep.json"];
    await renderAt("/models/about", clientFor(files));
    expect(host.textContent).toContain("Backtest figures unavailable");
    expect(host.textContent).toContain("No graded games yet");
    expect(host.querySelector('dl[aria-label^="Verifiable"]')!.textContent).not.toContain("Plays backtested");
  });

  it("shows an error with retry when the index fails", async () => {
    await renderAt("/models/about", clientFor({}));
    expect(host.querySelector('[role="alert"]')).not.toBeNull();
  });

  it("is linked from the overview hero", async () => {
    await renderAt("/models", clientFor(FILES));
    expect(host.querySelector('.mh-hero a[href="/models/about"]')).not.toBeNull();
  });

  it("computes champion, best baseline and reference from the backtest rows", () => {
    const f = backtestFigures(wpJson as unknown as GenericDetail)!;
    expect(f.champion).toBe("logit_combo");
    expect(f.model).toBeCloseTo(0.6334, 4);
    expect(f.baseline!.value).toBeCloseTo(0.6907, 4);
    expect(f.reference!.value).toBeCloseTo(0.6089, 4);
  });
});
