import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  isModelKey,
  MODEL_KEYS,
  modelHub,
  num,
  shortDate,
  type HubIndex,
  type ModelDetail,
  type ModelHubClient,
  type ModelKey,
} from "../../services/modelHub";
import { BacktestTable, ChampionChip, IntervalPlot, Limitations, Section } from "./parts";
import { EpPanels } from "./ep";
import { FgPanels } from "./fg";
import { FourthPanels } from "./fourth";
import { IngamePanels } from "./ingame";
import { RatingsPanels } from "./ratings";
import { spreadIndex, WpBoard, WpPanels } from "./wp";
import "./models.css";

type Load<T> = { status: "loading" } | { status: "error" } | { status: "ready"; data: T };

function useLoad<T>(fn: () => Promise<T>, deps: unknown[]): [Load<T>, () => void] {
  const [state, setState] = useState<Load<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    fn().then(
      (data) => !cancelled && setState({ status: "ready", data }),
      () => !cancelled && setState({ status: "error" }),
    );
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, attempt]);
  return [state, () => setAttempt((a) => a + 1)];
}

/** Sets the tab title while mounted and restores the previous one on the way out. */
function useDocumentTitle(title: string | null) {
  useEffect(() => {
    if (title === null) return;
    const previous = document.title;
    document.title = title;
    return () => {
      document.title = previous;
    };
  }, [title]);
}

function PageState({ state, retry }: { state: "loading" | "error"; retry: () => void }) {
  return state === "loading" ? (
    <div className="page-state" role="status">Loading models…</div>
  ) : (
    <div className="page-state" role="alert">
      The model lab is temporarily unavailable.
      <button type="button" className="page-state-retry" onClick={retry}>Try again</button>
    </div>
  );
}

const ORDINAL = ["01", "02", "03", "04", "05", "06"];
const CI_KEY: Record<ModelKey, "vsMarket" | "vsNflverse" | "vsTable"> = {
  wp_pregame: "vsMarket", ratings: "vsMarket", ep: "vsNflverse", fg: "vsNflverse", fourth: "vsTable", wp_ingame: "vsNflverse",
};
const CI_UNIT: Record<ModelKey, [string, number]> = { wp_pregame: ["log loss", 3], ratings: ["pts RMSE", 2], ep: ["log loss", 3], fg: ["log loss", 3], fourth: ["log loss", 3], wp_ingame: ["log loss", 3] };

function MetaStrip({ index }: { index: HubIndex }) {
  return (
    <dl className="mh-meta">
      <div><dt>Data through</dt><dd>{index.dataThrough.season} · Week {index.dataThrough.week}</dd></div>
      <div><dt>Frozen</dt><dd>{shortDate(index.prospective.cutoffUtc)}, before week 12 (FG: week 13; 4th down: week 15; in-game win probability: week 16)</dd></div>
      <div><dt>Published</dt><dd>{shortDate(index.generatedAt)}</dd></div>
      <div><dt>Source</dt><dd>nflverse play-by-play, 2011–{index.dataThrough.season}</dd></div>
    </dl>
  );
}

export function ModelsOverview({ client = modelHub }: { client?: ModelHubClient }) {
  const [state, retry] = useLoad(
    () => Promise.all([client.getIndex(), ...MODEL_KEYS.map((k) => client.getModel(k))])
      .then(([index, ...details]) => ({ index: index as HubIndex, details: details as ModelDetail[] })),
    [client],
  );
  useDocumentTitle("Model Lab — NFL Sideline");
  if (state.status !== "ready") return <PageState state={state.status} retry={() => { client.clearCache(); retry(); }} />;
  const { index, details } = state.data;
  const byKey = Object.fromEntries(details.map((d) => [d.key, d])) as Record<ModelKey, ModelDetail>;
  const wp = byKey.wp_pregame.key === "wp_pregame" ? byKey.wp_pregame : null;

  return (
    <div className="mh">
      <header className="mh-hero">
        <p className="mh-kicker">Model lab</p>
        <h1 className="mh-title">Six models, frozen before kickoff and graded every week since.</h1>
        <p className="mh-lede">
          Each model was trained on nflverse data from 2011, tested walk-forward on every week (every season, for field goals and fourth downs) from 2018 on, and chosen by
          a rule written down before the test. On {shortDate(index.prospective.cutoffUtc)} the first three champions were
          frozen; expected field goal joined later and was frozen before week 13, fourth-down decisions before week 15 and in-game win
          probability before week 16.
          Every game played after a model's freeze is one it had never seen.
        </p>
        <MetaStrip index={index} />
      </header>

      <ol className="mh-cards">
        {index.models.map((m, i) => {
          const h = m.headline;
          const ci = byKey[m.key]?.prospective[CI_KEY[m.key]] ?? null;
          const [unit, digits] = CI_UNIT[m.key];
          return (
            <li key={m.key} className="mh-card">
              <Link to={`/models/${m.key}`} className="mh-card-link">
                <p className="mh-card-n">{ORDINAL[i]}</p>
                <h2 className="mh-card-name">{m.name}</h2>
                <p className="mh-card-q">{m.question}</p>
                <div className="mh-card-score">
                  <p className="mh-stat"><span className="mh-stat-num">{num(h.value, digits)}</span>
                    <span className="mh-stat-label">{h.label} {h.lowerIsBetter ? "↓" : "↑"}</span></p>
                  <p className="mh-stat ref"><span className="mh-stat-num">{num(h.reference.value, digits)}</span>
                    <span className="mh-stat-label">{h.reference.label}</span></p>
                </div>
                <IntervalPlot ci={ci} label={h.reference.label.toLowerCase()} unit={unit} digits={digits} />
                <p className="mh-card-foot">
                  <span>{h.n.toLocaleString("en-US")} {h.unit} since {m.cutoffUtc ? shortDate(m.cutoffUtc) : "the freeze"}</span>
                  <span className="mh-card-go">Open model →</span>
                </p>
              </Link>
            </li>
          );
        })}
      </ol>

      {wp && wp.upcoming && wp.upcoming.games.length > 0 && (
        <Section id="next-week" kicker={`${wp.upcoming.season} · Week ${wp.upcoming.week}`} title="This week: win probability, model next to market"
          aside={<Link className="mh-aside-link" to="/models/wp_pregame">How the model works →</Link>}>
          <WpBoard games={wp.upcoming.games} threshold={wp.largeGapThresholdPp} notice={wp.marketNotice}
            spreads={spreadIndex(byKey.ratings)} />
        </Section>
      )}

      <Section id="method" kicker="Method" title="How the grading works">
        <ol className="mh-steps">
          <li>
            <span className="mh-step-n">1</span>
            <h3>Walk-forward backtest</h3>
            <p>Every candidate is trained only on the past and tested on the next week (the next season for field goals and fourth downs), from 2018 to {index.dataThrough.season}.
              Baselines (coin flip, pick'em, class frequencies) are mandatory.</p>
          </li>
          <li>
            <span className="mh-step-n">2</span>
            <h3>Rule fixed in advance</h3>
            <p>The champion is the candidate with the best pooled score, and it has to beat the baselines. The market and
              the nflverse model are shown as references, never chosen.</p>
          </li>
          <li>
            <span className="mh-step-n">3</span>
            <h3>Frozen, then graded</h3>
            <p>{index.prospective.rule} Intervals come from resampling whole games 2,000 times.</p>
          </li>
        </ol>
      </Section>
    </div>
  );
}

export function ModelDetailPage({ client = modelHub }: { client?: ModelHubClient }) {
  const { key } = useParams();
  const valid = isModelKey(key);
  const [state, retry] = useLoad<ModelDetail | null>(() => (valid ? client.getModel(key) : Promise.resolve(null)), [client, key]);
  const current = state.status === "ready" && state.data && state.data.key === key ? state.data : null;
  useDocumentTitle(current ? `${current.name} — Model Lab — NFL Sideline` : null);
  if (!valid || (state.status === "ready" && state.data === null)) {
    return (
      <div className="page-state" role="alert">
        No model with that name. <Link className="page-state-retry" to="/models">All models</Link>
      </div>
    );
  }
  if (state.status === "error") return <PageState state="error" retry={() => { client.clearCache(); retry(); }} />;
  if (!current) return <PageState state="loading" retry={retry} />;
  const d = current;
  const n = ORDINAL[MODEL_KEYS.indexOf(d.key)];
  const sel = d.backtest.rows.find((r) => r.selected);

  return (
    <div className="mh">
      <nav className="mh-crumb" aria-label="Breadcrumb">
        <Link to="/models">Model lab</Link>
        <span aria-hidden="true">/</span>
        <span>{d.name}</span>
      </nav>
      <header className="mh-hero detail">
        <p className="mh-kicker">Model {n} · {d.name}</p>
        <h1 className="mh-title">{d.question}</h1>
        <p className="mh-lede">{d.summary}</p>
        <ChampionChip champion={d.champion} />
      </header>

      {d.key === "wp_pregame" && <WpPanels d={d} client={client} />}
      {d.key === "ratings" && <RatingsPanels d={d} />}
      {d.key === "ep" && <EpPanels d={d} />}
      {d.key === "fg" && <FgPanels d={d} />}
      {d.key === "fourth" && <FourthPanels d={d} />}
      {d.key === "wp_ingame" && <IngamePanels d={d} />}

      <Section id="backtest" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]} · ${d.backtest.splits} splits`}
        title="How the champion was chosen">
        <p className="mh-rule"><b>Rule, written before the test:</b> {d.backtest.selectionRule}</p>
        <BacktestTable backtest={d.backtest} />
        {sel && (
          <p className="mh-note">
            Champion <code>{sel.model}</code>{d.backtest.beatsBaselines ? " beat every baseline" : " did not beat the baselines"}.
            Numbers are pooled: predictions from all splits concatenated, then scored once. ↓ lower is better.
          </p>
        )}
      </Section>

      <Section id="limits" kicker="Read before using" title="Limitations">
        <Limitations items={d.limitations} />
      </Section>

      <footer className="mh-prov">
        <span>Target: {d.target}</span>
        <span>Data through {d.dataThrough.season} · W{String(d.dataThrough.week).padStart(2, "0")}</span>
        <span>Build {d.buildSha256}</span>
        {d.backtest.dataSha256 && <span>Backtest data {d.backtest.dataSha256}</span>}
        {d.champion.codeSha256 && <span>Code {d.champion.codeSha256}</span>}
        <span>Published {shortDate(d.generatedAt)}</span>
      </footer>
    </div>
  );
}
