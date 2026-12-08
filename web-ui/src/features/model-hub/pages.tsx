import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  modelHub,
  num,
  shortDate,
  type GenericDetail,
  type HubIndex,
  type HubIndexModel,
  type ModelHubClient,
} from "../../services/modelHub";
import { BacktestTable, ChampionChip, IntervalPlot, Limitations, Section } from "./parts";
import { freezeStory, freezeSummary, modelsTitle } from "./freeze";
import { GenericProspective } from "./generic";
import { modelEntry } from "./registry";
import { spreadIndex, WpBoard } from "./wp";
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

const ordinal = (i: number) => String(i + 1).padStart(2, "0");

function MetaStrip({ index }: { index: HubIndex }) {
  const label = (m: HubIndexModel) => modelEntry(m.key)?.shortLabel ?? m.name.toLowerCase();
  return (
    <dl className="mh-meta">
      <div><dt>Data through</dt><dd>{index.dataThrough.season} · Week {index.dataThrough.week}</dd></div>
      <div><dt>Frozen</dt><dd>{freezeSummary(index, label)}</dd></div>
      <div><dt>Published</dt><dd>{shortDate(index.generatedAt)}</dd></div>
      <div><dt>Source</dt><dd>nflverse play-by-play, 2011–{index.dataThrough.season}</dd></div>
    </dl>
  );
}

/** "This week" board: needs the win-probability and ratings files, and must never take the overview down with it. */
function NextWeek({ client }: { client: ModelHubClient }) {
  const [state] = useLoad(
    () => Promise.all([client.getModel("wp_pregame"), client.getModel("ratings").catch(() => null)])
      .then(([wp, ratings]) => (wp.key === "wp_pregame" ? { wp, ratings } : null))
      .catch(() => null),
    [client],
  );
  if (state.status !== "ready" || !state.data) return null;
  const { wp, ratings } = state.data;
  if (!wp.upcoming || wp.upcoming.games.length === 0) return null;
  return (
    <Section id="next-week" kicker={`${wp.upcoming.season} · Week ${wp.upcoming.week}`} title="This week: win probability, model next to market"
      aside={<Link className="mh-aside-link" to="/models/wp_pregame">How the model works →</Link>}>
      <WpBoard games={wp.upcoming.games} threshold={wp.largeGapThresholdPp} notice={wp.marketNotice}
        spreads={spreadIndex(ratings)} />
    </Section>
  );
}

export function ModelsOverview({ client = modelHub }: { client?: ModelHubClient }) {
  const [state, retry] = useLoad(() => client.getIndex(), [client]);
  useDocumentTitle("Model Lab — NFL Sideline");
  if (state.status !== "ready") return <PageState state={state.status} retry={() => { client.clearCache(); retry(); }} />;
  const index = state.data;
  const hasWp = index.models.some((m) => m.key === "wp_pregame");

  return (
    <div className="mh">
      <header className="mh-hero">
        <p className="mh-kicker">Model lab</p>
        <h1 className="mh-title">{modelsTitle(index.models.length)}</h1>
        <p className="mh-lede">
          Each model was trained on nflverse data from 2011, tested walk-forward on every week (every season, for field goals and fourth downs) from 2018 on, and chosen by
          a rule written down before the test. {freezeStory(index)}
          {" "}Every game played after a model's freeze is one it had never seen.
        </p>
        <MetaStrip index={index} />
        <p><Link className="mh-aside-link" to="/models/about">About this lab: method, results and code →</Link></p>
      </header>

      <ol className="mh-cards">
        {index.models.map((m, i) => {
          const h = m.headline;
          const digits = m.digits ?? 3;
          return (
            <li key={m.key} className="mh-card">
              <Link to={`/models/${m.key}`} className="mh-card-link">
                <p className="mh-card-n">{ordinal(i)}</p>
                <h2 className="mh-card-name">{m.name}</h2>
                <p className="mh-card-q">{m.question}</p>
                <div className="mh-card-score">
                  <p className="mh-stat"><span className="mh-stat-num">{num(h.value, digits)}</span>
                    <span className="mh-stat-label">{h.label} {h.lowerIsBetter ? "↓" : "↑"}</span></p>
                  <p className="mh-stat ref"><span className="mh-stat-num">{num(h.reference.value, digits)}</span>
                    <span className="mh-stat-label">{h.reference.label}</span></p>
                </div>
                <IntervalPlot ci={m.pairedInterval ?? null} label={h.reference.label.toLowerCase()} unit={m.metricUnit ?? ""} digits={digits} />
                <p className="mh-card-foot">
                  <span>{h.n.toLocaleString("en-US")} {h.unit} since {m.cutoffUtc ? shortDate(m.cutoffUtc) : "the freeze"}</span>
                  <span className="mh-card-go">Open model →</span>
                </p>
              </Link>
            </li>
          );
        })}
      </ol>

      {hasWp && <NextWeek client={client} />}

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
  // The index decides which keys exist; a model file is only requested for a key the index lists.
  const [state, retry] = useLoad<{ d: GenericDetail; entry: HubIndexModel; position: number } | null>(
    async () => {
      const index = await client.getIndex();
      const position = index.models.findIndex((m) => m.key === key);
      if (position < 0) return null;
      return { d: await client.getModel(key as string), entry: index.models[position], position };
    },
    [client, key],
  );
  const current = state.status === "ready" && state.data && state.data.d.key === key ? state.data : null;
  useDocumentTitle(current ? `${current.d.name} — Model Lab — NFL Sideline` : null);
  if (state.status === "ready" && state.data === null) {
    return (
      <div className="page-state" role="alert">
        No model with that name. <Link className="page-state-retry" to="/models">All models</Link>
      </div>
    );
  }
  if (state.status === "error") return <PageState state="error" retry={() => { client.clearCache(); retry(); }} />;
  if (!current) return <PageState state="loading" retry={retry} />;
  const { d, entry } = current;
  const n = ordinal(current.position);
  const registered = modelEntry(d.key);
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

      {registered ? <registered.Panels d={d} client={client} /> : <GenericProspective d={d} entry={entry} />}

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
