import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  countWord,
  intervalVerdict,
  modelHub,
  num,
  shortDate,
  signed,
  type GenericDetail,
  type HubIndex,
  type ModelHubClient,
} from "../../services/modelHub";
import { Section } from "./parts";
import { backtestFigures, METRIC_LABEL, CASE_STUDY_AS_OF, CASE_STUDY_FACTS, REPO, type BacktestFigures } from "./aboutData";
import "./models.css";
import "./about.css";

const blob = (path: string) => `${REPO}/blob/main/${path}`;
const tree = (path: string) => `${REPO}/tree/main/${path}`;

type State = { status: "loading" } | { status: "error" } | { status: "ready"; index: HubIndex; details: Map<string, GenericDetail> };

function useLab(client: ModelHubClient): [State, () => void] {
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    (async () => {
      const index = await client.getIndex();
      // A model file that fails to load only removes its own numbers; the page stays up.
      const settled = await Promise.allSettled(index.models.map((m) => client.getModel(m.key)));
      const details = new Map<string, GenericDetail>();
      settled.forEach((r, i) => r.status === "fulfilled" && details.set(index.models[i].key, r.value));
      if (!cancelled) setState({ status: "ready", index, details });
    })().catch(() => !cancelled && setState({ status: "error" }));
    return () => {
      cancelled = true;
    };
  }, [client, attempt]);
  return [state, () => { client.clearCache(); setAttempt((a) => a + 1); }];
}

const DIGITS: Record<string, number> = { log_loss: 4, rmse: 3 };

const PIPELINE: { name: string; what: string; file: string }[] = [
  { name: "nflverse", what: "Public play-by-play and schedules, 2011 on", file: "research/model_hub/acquire.py" },
  { name: "Acquire", what: "Content-addressed Parquet; the manifest is written only after every file validates", file: "research/model_hub/acquire.py" },
  { name: "Feature store", what: "build_id = hash of data, code and parameters; as-of features only", file: "research/model_hub/features.py" },
  { name: "Walk-forward backtest", what: "Splits as data, mandatory baselines, rule fixed before the run", file: "research/model_hub/backtest.py" },
  { name: "Registry", what: "MLflow alias “champion”; parameters in JSON plus code, no pickle", file: "research/model_hub/register.py" },
  { name: "Prospective freeze", what: "Version, params hash and cutoff recorded; graded only on later games", file: "research/model_hub/prospective.py" },
  { name: "Publish", what: "Static JSON contract, schema version 1", file: "research/model_hub/publish.py" },
  { name: "This site", what: "Static pages on Vercel, GET-only, no model server", file: "docs/model-hub-contract.md" },
];

function Stat({ value, label, note }: { value: ReactNode; label: string; note?: string }) {
  return (
    <div className="ab-stat">
      <dt>{label}</dt>
      <dd><span className="ab-stat-num">{value}</span>{note && <span className="ab-stat-note">{note}</span>}</dd>
    </div>
  );
}

function ExtLink({ href, children }: { href: string; children: ReactNode }) {
  return <a className="ab-ext" href={href} target="_blank" rel="noopener noreferrer">{children}<span className="sr-only"> (opens GitHub in a new tab)</span></a>;
}

function Code({ path, folder = false }: { path: string; folder?: boolean }) {
  return <ExtLink href={folder ? tree(path) : blob(path)}><code>{path}</code></ExtLink>;
}

function Diagram() {
  return (
    <figure className="ab-figure">
      <ol className="ab-flow" aria-label="Pipeline from public data to the published site, in order">
        {PIPELINE.map((s, i) => (
          <li key={s.name} className="ab-flow-step">
            <span className="ab-flow-n" aria-hidden="true">{String(i + 1).padStart(2, "0")}</span>
            <h3>{s.name}</h3>
            <p>{s.what}</p>
            <ExtLink href={blob(s.file)}><code>{s.file.split("/").pop()}</code></ExtLink>
          </li>
        ))}
      </ol>
      <figcaption className="mh-note">
        Models run offline. Only the published JSON reaches production, so the site needs no model server.
        The fourth-down layer combines the trained conversion model with the frozen field-goal and expected-points models and hand-written rules.
      </figcaption>
    </figure>
  );
}

function AboutBody({ index, details }: { index: HubIndex; details: Map<string, GenericDetail> }) {
  const figures = index.models
    .map((m) => details.get(m.key))
    .map((d) => (d ? backtestFigures(d) : null));
  const byKey = new Map(figures.filter((f): f is BacktestFigures => f !== null).map((f) => [f.key, f]));
  const wp = details.get("wp_pregame");
  const ep = byKey.get("ep");
  const seasons = wp?.backtest.testSeasons ?? null;
  const games = byKey.get("wp_pregame")?.n ?? null;
  const prospective = index.models.filter((m) => m.pairedInterval);
  const withData = prospective.filter((m) => m.headline.n > 0);
  const excludesZero = withData.filter((m) => intervalVerdict(m.pairedInterval ?? null) !== "unclear").length;
  const F = CASE_STUDY_FACTS;
  const fmt = (n: number) => n.toLocaleString("en-US");

  return (
    <div className="mh ab">
      <nav className="mh-crumb" aria-label="Breadcrumb">
        <Link to="/models">Model lab</Link>
        <span aria-hidden="true">/</span>
        <span>About this lab</span>
      </nav>

      <header className="mh-hero detail">
        <p className="mh-kicker">Case study</p>
        <h1 className="mh-title">A model lab built to be checked</h1>
        <p className="mh-lede">
          {countWord(index.models.length)} models on public NFL data, each chosen by a rule written before the test, frozen before the games it is graded on,
          and published with its losses next to its wins. One person, no model server, no pickle files. None of it is betting advice.
        </p>
        <dl className="ab-stats" aria-label="Verifiable numbers read from the published data">
          <Stat value={index.models.length} label="Models" />
          {seasons && <Stat value={`${seasons[0]}–${seasons[1]}`} label="Walk-forward test" />}
          {wp && <Stat value={wp.backtest.splits} label="Weekly splits" note="game-level models" />}
          {games !== null && <Stat value={fmt(games)} label="Games backtested" />}
          {ep && <Stat value={fmt(ep.n)} label="Plays backtested" note="expected points" />}
          <Stat value={`W${index.dataThrough.week} ${index.dataThrough.season}`} label="Data through" note={`published ${shortDate(index.generatedAt)}`} />
        </dl>
        <dl className="ab-stats quiet" aria-label={`Figures from the written case study, as of ${CASE_STUDY_AS_OF}`}>
          <Stat value={`${F.testFunctions} in ${F.testModules} modules`} label="Test functions" note={`as of ${CASE_STUDY_AS_OF}`} />
          <Stat value={`H-D1 – H-D${F.decisions}`} label="Written decisions" note={`as of ${CASE_STUDY_AS_OF}`} />
          <Stat value={`${F.seasonsAcquired} seasons`} label="Data acquired" note={`${F.firstSeason} on, as of ${CASE_STUDY_AS_OF}`} />
        </dl>
        <p className="ab-links">
          <ExtLink href={REPO}>Code on GitHub</ExtLink>
          <Link className="mh-aside-link" to="/models">Open the live models →</Link>
        </p>
      </header>

      <Section id="problem" kicker="01 · Problem" title="A portfolio piece about process, not a leaderboard screenshot">
        <ul className="ab-list">
          <li><b>Public data only.</b> Everything comes from nflverse through <code>nflreadpy</code>: play-by-play and schedules from {F.firstSeason}.</li>
          <li><b>One person.</b> With no review team the guardrails had to be mechanical: tests, hashes, refusals in code, and decisions written down before results (<Code path="docs/plans/model-hub-v1/DECISIONS.md" />).</li>
          <li><b>No model server.</b> Production is a static site that reads JSON only. Training, serving and publication are separate steps.</li>
        </ul>
      </Section>

      <Section id="method" kicker="02 · Method" title="Four habits that keep the numbers honest">
        <ol className="mh-steps ab-steps4">
          <li>
            <span className="mh-step-n">1</span>
            <h3>Walk-forward backtest</h3>
            <p>Train on the past, test on what comes next. Game-level models use one split per week; play-level models one per season. Baselines are mandatory.</p>
          </li>
          <li>
            <span className="mh-step-n">2</span>
            <h3>Rule before the test</h3>
            <p>The selection rule is a fixed string stored with the run: lowest pooled primary metric, and it must beat the best baseline. The registry refuses a model that did not.</p>
          </li>
          <li>
            <span className="mh-step-n">3</span>
            <h3>Prospective freeze</h3>
            <p>Each champion is recorded with its version, parameter hash and a cutoff. Freezing is refused if later data exists, and a changed champion is refused at grading time.</p>
          </li>
          <li>
            <span className="mh-step-n">4</span>
            <h3>Leakage review</h3>
            <p>Features are as-of kickoff. Tests change one game and assert no earlier row moves; a split where training is not strictly earlier than test is refused before any model trains.</p>
          </li>
        </ol>
        <p className="mh-note">
          Intervals on the live pages come from a paired bootstrap that resamples whole games (2,000 resamples), because plays within a game are correlated.
          Market lines and the nflverse models are references shown for scale, never features and never selection targets.
        </p>
      </Section>

      <Section id="results" kicker="03 · Results" title="Where the models win, and where they do not"
        aside={<span className="mh-aside-note">Pooled walk-forward test, lower is better</span>}>
        <div className="ab-table-wrap" role="region" aria-label="Backtest results by model" tabIndex={0}>
          <table className="ab-table">
            <caption className="sr-only">Champion against best baseline and best reference in the walk-forward backtest</caption>
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Metric</th>
                <th scope="col" className="num">Test size</th>
                <th scope="col" className="num">Champion</th>
                <th scope="col" className="num">Best baseline</th>
                <th scope="col" className="num">Reference</th>
              </tr>
            </thead>
            <tbody>
              {index.models.map((m) => {
                const f = byKey.get(m.key);
                const digits = f ? DIGITS[f.metric] ?? 3 : 3;
                return (
                  <tr key={m.key}>
                    <th scope="row"><Link to={`/models/${m.key}`}>{m.name}</Link><span className="ab-sub"><code>{m.champion.algorithm}</code></span></th>
                    {f ? (
                      <>
                        <td>{METRIC_LABEL[f.metric] ?? f.metric}</td>
                        <td className="num">{fmt(f.n)}</td>
                        <td className="num strong">{num(f.model, digits)}</td>
                        <td className="num">{f.baseline ? <>{num(f.baseline.value, digits)}<span className="ab-sub">{f.baseline.name}</span></> : "—"}</td>
                        <td className="num">{f.reference ? <>{num(f.reference.value, digits)}<span className="ab-sub">{f.reference.name}</span></> : "—"}</td>
                      </>
                    ) : (
                      <td colSpan={5} className="mh-muted">Backtest figures unavailable right now.</td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <ul className="ab-list">
          <li><b>Beating a baseline is not beating the market.</b> Where a market reference exists, the closing spread and moneyline are better than the models. They stay on the page so the gap stays visible, and they are never used as features.</li>
          <li><b>Some gains are tiny.</b> The field-goal champion beats a plain distance curve by about 0.0014 log loss. Candidates with weather, roof and game state calibrated better but lost on the pre-declared rule, so the simpler curve won.</li>
          <li><b>Pre-game win probability is a near-tie among candidates.</b> The five sit within about 0.003 log loss, and a bootstrap by week showed the gap to plain Elo includes zero. The card says plain Elo is equivalent in practice.</li>
          <li><b>One place I broke my own rule.</b> The recency-weighted expected-points candidates were created after I saw the first model&apos;s bias, and the same test then chose among them. The gain is about 0.0003 log loss, the size of the noise, so the model card says the clean evidence is prospective.</li>
        </ul>

        <h3 className="ab-h3">Since each freeze</h3>
        <p className="mh-muted">
          Read from the published index. {withData.length > 0
            ? `${excludesZero} of ${withData.length} intervals with graded data exclude zero.`
            : "No model has graded data yet."} Small samples decide nothing.
        </p>
        <div className="ab-table-wrap" role="region" aria-label="Results since each model was frozen" tabIndex={0}>
          <table className="ab-table">
            <caption className="sr-only">Prospective results since each freeze, with a 95% interval of the difference from the reference</caption>
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col" className="num">Graded</th>
                <th scope="col" className="num">Model</th>
                <th scope="col" className="num">Reference</th>
                <th scope="col" className="num">Difference (95% interval)</th>
              </tr>
            </thead>
            <tbody>
              {index.models.map((m) => {
                const h = m.headline;
                const digits = m.digits ?? 3;
                const ci = m.pairedInterval;
                const graded = h.n > 0 && h.value !== null;
                return (
                  <tr key={m.key}>
                    <th scope="row"><Link to={`/models/${m.key}`}>{m.name}</Link></th>
                    <td className="num">{fmt(h.n)} <span className="ab-sub">{h.unit}</span></td>
                    {graded ? (
                      <>
                        <td className="num strong">{num(h.value, digits)}</td>
                        <td className="num">{num(h.reference.value, digits)}<span className="ab-sub">{h.reference.label}</span></td>
                        <td className="num">{ci && ci.diff !== null
                          ? <>{signed(ci.diff, digits)} ({signed(ci.lo, digits)} to {signed(ci.hi, digits)})</>
                          : "—"}</td>
                      </>
                    ) : (
                      <td colSpan={3} className="mh-muted">No graded games yet. Frozen {m.cutoffUtc ? shortDate(m.cutoffUtc) : "before play"}.</td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>

      <Section id="architecture" kicker="04 · Architecture" title="From public data to a static page">
        <Diagram />
        <ul className="ab-list">
          <li><b>Content-addressed acquisition.</b> Raw files are named by sha256 and never overwritten, and the manifest is written last. A refresh that shrinks a table by more than 1% fails unless forced.</li>
          <li><b>Reproducible builds.</b> The build id hashes acquisition, feature code and parameters; a test checks that two builds in different homes match.</li>
          <li><b>One harness for every model.</b> A model implements <code>fit</code>, <code>predict</code> and <code>params</code>. Data and code are fingerprinted, so an edit re-runs the backtest instead of reusing old metrics.</li>
          <li><b>Serving without pickle.</b> Models persist as JSON parameters plus code. A test fails if any <code>.pkl</code>, <code>.joblib</code> or similar file is registered, and another refuses a load after <code>params.json</code> is edited.</li>
        </ul>
      </Section>

      <Section id="fourth-down" kicker="05 · Deep dive" title="The reality check that caught my own formula">
        <p className="ab-prose">
          The fourth-down layer combines a trained conversion model with the frozen field-goal and expected-points models and a hand-written decision layer.
          I cannot observe what would have happened after the option a team did not pick, so the check compares the value the layer predicted for the option the team chose with the points that actually followed.
          That is a calibration check, not proof that its recommendations win.
        </p>
        <p className="ab-prose">
          It exposed a one-point error in the first design. The field-goal option sat 0.97 points below what actually followed. Nothing was fitted to the data;
          I changed the definition so a touchdown is 7 and a made field goal is 3, the unit expected points uses everywhere. The old formula stays in the output as a sensitivity run.
          The correction came after seeing the check on design-phase data, so that check is not blind. The clean evidence is the prospective sample, which starts at the fourth-down cutoff.
        </p>
        <p className="ab-links"><Link className="mh-aside-link" to="/models/fourth">See the fourth-down model →</Link></p>
      </Section>

      <Section id="decisions" kicker="06 · Trade-offs" title="Decisions, and what did not work">
        <ul className="ab-list">
          <li><b>Mechanical guardrails over discipline.</b> Cost: more code and slower iteration. Benefit: a bug like inverted team codes (160 rows, caught by a test) fails the build instead of shipping.</li>
          <li><b>Simple champions.</b> When a richer model does not win on the pre-declared rule, the simple one ships, even when the richer one calibrates better.</li>
          <li><b>Field-goal model underpredicts long kicks since 2020</b> by 2 to 4 points of probability, because kickers keep improving. I did not patch it after seeing this, and the page says so.</li>
          <li><b>Expected points has a level bias</b> as scoring per play drifted upward; recency weighting reduces it but does not remove it. It also ignores the score.</li>
          <li><b>Win probability overrates the home team</b> by about 2.5 points and does not see injuries, the starting quarterback or weather.</li>
          <li><b>Selection bias in fourth downs.</b> Teams go for it when they expect to convert, so the model estimates the chance given an attempt.</li>
          <li><b>Manual publishing.</b> Numbers age until the next run, and the site shows the week of the data.</li>
        </ul>
        <p className="mh-note">Each model page lists its own limitations in full.</p>
      </Section>

      <Section id="next" kicker="07 · Next" title="What I would do next">
        <ul className="ab-list">
          <li><b>Weekly automation in CI,</b> with the freeze check as a gate and a human review of the published diff.</li>
          <li><b>Grade the fourth-down layer</b> as attempts arrive; the sample stays small this season and continues in 2027.</li>
          <li><b>Player-level models and drift monitoring,</b> parked in the original plan.</li>
        </ul>
      </Section>

      <Section id="evidence" kicker="08 · Evidence" title="Check it yourself">
        <div className="mh-grid-2 ab-evidence">
          <div>
            <h3 className="ab-h3">Models on this site</h3>
            <ul className="ab-list tight">
              {index.models.map((m) => (
                <li key={m.key}><Link to={`/models/${m.key}`}>{m.name}</Link> <span className="ab-sub inline"><code>{m.champion.algorithm}</code> v{m.champion.version}</span></li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="ab-h3">Code and documents on GitHub</h3>
            <ul className="ab-list tight">
              <li><Code path="research/model_hub" folder /> — pipeline, harness, models, tests</li>
              <li><Code path="docs/plans/model-hub-v1/cards" folder /> — model cards</li>
              <li><Code path="docs/plans/model-hub-v1/DECISIONS.md" /> — written decisions</li>
              <li><Code path="docs/plans/model-hub-v1/GUARDRAILS.md" /> — leakage and publication rules</li>
              <li><Code path="docs/model-hub-contract.md" /> — public JSON contract</li>
              <li><Code path="docs/runbooks/model-hub-weekly.md" /> — weekly runbook</li>
              <li><Code path="docs/portfolio/model-lab-case-study.md" /> — the long version</li>
            </ul>
          </div>
        </div>
      </Section>
    </div>
  );
}

export function ModelLabAbout({ client = modelHub }: { client?: ModelHubClient }) {
  const [state, retry] = useLab(client);
  useEffect(() => {
    const previous = document.title;
    document.title = "About the Model Lab — NFL Sideline";
    return () => {
      document.title = previous;
    };
  }, []);
  if (state.status === "loading") return <div className="page-state" role="status">Loading…</div>;
  if (state.status === "error") {
    return (
      <div className="page-state" role="alert">
        The model lab is temporarily unavailable.
        <button type="button" className="page-state-retry" onClick={retry}>Try again</button>
      </div>
    );
  }
  return <AboutBody index={state.index} details={state.details} />;
}
