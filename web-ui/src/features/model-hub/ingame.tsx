import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  intervalVerdict,
  num,
  pct,
  shortDate,
  signed,
  type Interval,
  type WpIngameDetail,
} from "../../services/modelHub";
import { CalibrationChart, ChartFrame, IntervalPlot, Section, SeriesChart, TeamTag, WeeklyTable } from "./parts";

const axisTick = { fill: "#9aa0a8", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" };
const tooltipStyle = {
  background: "#181b1f",
  border: "1px solid #2b3037",
  borderRadius: 4,
  fontFamily: "IBM Plex Mono, monospace",
  fontSize: 11,
  color: "#f4f5f7",
};

/** Compact interval for a table cell: model minus reference, zero in the middle, shared scale across rows. */
function Forest({ ci, span, label }: { ci: Interval; span: number; label: string }) {
  const verdict = intervalVerdict(ci);
  if (ci.diff === null || ci.lo === null || ci.hi === null) return <span className="mh-muted">—</span>;
  const x = (v: number) => 50 + (v / span) * 46;
  return (
    <svg className={`ig-forest ${verdict ?? ""}`} viewBox="0 0 100 14" preserveAspectRatio="none" role="img"
      aria-label={`${label}: ${signed(ci.diff, 3)}, 95% interval ${signed(ci.lo, 3)} to ${signed(ci.hi, 3)}`}>
      <line x1="50" x2="50" y1="1" y2="13" className="ig-forest-zero" />
      <line x1={x(ci.lo)} x2={x(ci.hi)} y1="7" y2="7" className="ig-forest-bar" />
      <line x1={x(ci.diff)} x2={x(ci.diff)} y1="7" y2="7" className="ig-forest-dot" />
    </svg>
  );
}

const READ = { better: "Model ahead", worse: "Reference ahead", unclear: "Level" } as const;

function Read({ ci }: { ci: Interval }) {
  const v = intervalVerdict(ci);
  return v ? <span className={`ig-read ${v}`}>{READ[v]}</span> : null;
}

function Scoreboard({ d }: { d: WpIngameDetail }) {
  const c = d.backtest.comparisons;
  const span = Math.max(...c.rows.flatMap((r) => [Math.abs(r.logLoss.lo ?? 0), Math.abs(r.logLoss.hi ?? 0)])) * 1.1;
  const ll = (name: string) => d.backtest.rows.find((r) => r.model === name)?.metrics.log_loss ?? null;
  return (
    <>
      <div className="mh-score ig-score">
        <div className="mh-score-main">
          <p className="mh-stat"><span className="mh-stat-num">{num(ll(d.backtest.selected))}</span>
            <span className="mh-stat-label">Model log loss ↓</span></p>
          <p className="mh-stat ref"><span className="mh-stat-num">{num(ll("nflverse_wp"))}</span>
            <span className="mh-stat-label">nflverse wp, no betting line</span></p>
          <p className="mh-stat ref"><span className="mh-stat-num">{num(ll("nflverse_vegas_wp"))}</span>
            <span className="mh-stat-label">nflverse vegas_wp, with line</span></p>
          <p className="mh-stat ref"><span className="mh-stat-num">{num(ll("formula_prior"))}</span>
            <span className="mh-stat-label">Best baseline</span></p>
        </div>
      </div>
      <div className="mh-table-wrap">
        <table className="mh-table ig-compare">
          <caption className="sr-only">Model log loss minus each reference, pooled over the backtest, with a 95% interval</caption>
          <thead>
            <tr>
              <th scope="col">Compared with</th>
              <th scope="col">Kind</th>
              <th scope="col" className="num">Model − reference</th>
              <th scope="col" className="num">95% interval</th>
              <th scope="col" className="ig-plot-col">Gap (left of zero: model better)</th>
              <th scope="col">Reading</th>
            </tr>
          </thead>
          <tbody>
            {c.rows.map((r) => (
              <tr key={r.reference} className={r.reference === "nflverse_vegas_wp" ? "ig-hard" : undefined}>
                <th scope="row"><span className="mh-model-name">{r.reference}</span><span className="mh-model-label">{r.label}</span></th>
                <td>{r.role === "baseline" ? "Baseline" : "Reference"}</td>
                <td className="num hl">{signed(r.logLoss.diff, 3)}</td>
                <td className="num">{signed(r.logLoss.lo, 3)} to {signed(r.logLoss.hi, 3)}</td>
                <td className="ig-plot-col"><Forest ci={r.logLoss} span={span} label={`Model minus ${r.reference}, log loss`} /></td>
                <td><Read ci={r.logLoss} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mh-note">
        Log loss per play, 2018 to {d.dataThrough.season}; every interval resamples the {c.games.toLocaleString("en-US")} test games
        2,000 times. The model beats every baseline and nflverse&apos;s wp, which does not use the betting line. It loses to
        nflverse&apos;s vegas_wp, which starts from the line. The reason is the model&apos;s starting point: it only knows a
        team-strength prior from the pre-game model and never sees the market. {c.note}
      </p>
    </>
  );
}

function BandTable({ d }: { d: WpIngameDetail }) {
  const rows = d.bands.rows;
  const span = Math.max(...rows.flatMap((b) => [b.vs.nflverse, b.vs.vegas].flatMap((c) => [Math.abs(c.lo ?? 0), Math.abs(c.hi ?? 0)]))) * 1.1;
  return (
    <>
      <div className="mh-table-wrap">
        <table className="mh-table ig-bands">
          <caption className="sr-only">Log loss by time left, and the model minus nflverse wp and vegas_wp with 95% intervals</caption>
          <thead>
            <tr>
              <th scope="col">Time left</th>
              <th scope="col" className="num">Plays</th>
              <th scope="col" className="num">Model</th>
              <th scope="col" className="num">− nflverse wp</th>
              <th scope="col" className="ig-plot-col">Against nflverse wp</th>
              <th scope="col" className="num">− vegas_wp</th>
              <th scope="col" className="ig-plot-col">Against vegas_wp</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((b) => (
              <tr key={b.band}>
                <th scope="row">{b.label}</th>
                <td className="num">{b.n.toLocaleString("en-US")}</td>
                <td className="num hl">{num(b.logLoss.model, 3)}</td>
                <td className="num">{signed(b.vs.nflverse.diff, 3)}</td>
                <td className="ig-plot-col"><Forest ci={b.vs.nflverse} span={span} label={`${b.label}, model minus nflverse wp`} /></td>
                <td className="num">{signed(b.vs.vegas.diff, 3)}</td>
                <td className="ig-plot-col"><Forest ci={b.vs.vegas} span={span} label={`${b.label}, model minus vegas_wp`} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mh-note">Log loss per play, model minus reference, with 95% intervals; left of zero is the model ahead. Against
        nflverse&apos;s wp the model leads early, when the team-strength prior still matters, is level through the middle of the
        game and trails in the last two minutes. Against vegas_wp it trails in every band.</p>
    </>
  );
}

function ExampleChart({ d }: { d: WpIngameDetail }) {
  const e = d.example;
  if (!e) return null;
  const rows = e.points.map((p) => ({ minute: (3600 - p.clock) / 60, model: p.model, nflverse: p.nflverse, vegas: p.vegas }));
  return (
    <Section id="example" kicker={`${e.season} · Week ${e.week} · ${shortDate(e.kickoffUtc)}`} title="One game, play by play"
      aside={<span className="mh-aside-note">Chance that {e.home} wins, before every snap</span>}>
      <p className="ig-final">
        <TeamTag team={e.away} strong={e.awayScore > e.homeScore} /> {e.awayScore} <span className="mh-at">at</span>{" "}
        <TeamTag team={e.home} strong={e.homeScore > e.awayScore} /> {e.homeScore}
      </p>
      <ChartFrame label={`Chance that ${e.home} wins ${e.away} at ${e.home}, before every play: our model, nflverse wp and nflverse vegas_wp`} height={300}>
        <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
          <CartesianGrid stroke="#21262d" vertical={false} />
          <XAxis type="number" dataKey="minute" domain={[0, 60]} ticks={[0, 15, 30, 45, 60]} tick={axisTick} tickLine={false}
            axisLine={{ stroke: "#2b3037" }} tickFormatter={(v: number) => (v === 0 ? "Kickoff" : v === 60 ? "Final" : `Q${v / 15 + 1}`)}
            label={{ value: "Game time (quarter starts)", position: "insideBottom", offset: -10, fill: "#6b7280", fontSize: 11 }} />
          <YAxis type="number" domain={[0, 1]} tick={axisTick} tickLine={false} axisLine={false} width={48}
            tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
          <Tooltip contentStyle={tooltipStyle} labelFormatter={(v) => `${Math.floor(Number(v))}:${String(Math.round((Number(v) % 1) * 60)).padStart(2, "0")} played`}
            formatter={(v) => (typeof v === "number" ? pct(v, 0) : String(v))} />
          <Legend wrapperStyle={{ fontFamily: "IBM Plex Mono, monospace", fontSize: 11, color: "#9aa0a8", paddingTop: 12 }} />
          <Line dataKey="model" name="Our model" stroke="var(--accent)" strokeWidth={2.4} dot={false} isAnimationActive={false} connectNulls />
          <Line dataKey="nflverse" name="nflverse wp" stroke="#f4f5f7" strokeWidth={1.5} strokeDasharray="6 4" dot={false} isAnimationActive={false} connectNulls />
          <Line dataKey="vegas" name="nflverse vegas_wp" stroke="#ff9f43" strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls />
        </LineChart>
      </ChartFrame>
      <p className="mh-note">{e.selection} The line moves at every snap; vegas_wp starts from the betting line, ours from the
        pre-game team-strength prior.</p>
    </Section>
  );
}

export function IngamePanels({ d }: { d: WpIngameDetail }) {
  const p = d.prospective;
  const cal = d.calibrationByBand;
  const bySeason = d.backtest.bySeason ?? [];
  const bandCurves = Object.fromEntries(cal.bands.map((b, i) => [`band${i + 1}`, b.points]));
  const bandNames = Object.fromEntries(cal.bands.map((b, i) => [`band${i + 1}`, b.label]));
  return (
    <>
      <Section id="scoreboard" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]} · ${d.backtest.comparisons.games.toLocaleString("en-US")} games`}
        title="Ahead of nflverse's wp, behind its vegas_wp">
        <Scoreboard d={d} />
      </Section>

      <Section id="by-time" kicker="Backtest, by time left" title="The lead is early in the game"
        aside={<span className="mh-aside-note">Model minus nflverse, log loss per play</span>}>
        <BandTable d={d} />
      </Section>

      <ExampleChart d={d} />

      <Section id="calibration" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]}`} title="Calibration, and where it breaks">
        <div className="mh-grid-2">
          <div>
            {d.backtest.calibration && (
              <CalibrationChart curves={d.backtest.calibration} names={{ model: "Model", nflverse: "nflverse wp", vegas: "nflverse vegas_wp" }}
                label="Calibration: predicted chance that the team with the ball wins against how often it won, by decile, whole game"
                domain={[0, 1]} digits={2} />
            )}
            <p className="mh-note">Whole game: each dot is a tenth of the test plays. On the dashed line, a 70% chance wins 70% of the time.</p>
          </div>
          <div>
            <CalibrationChart curves={bandCurves} names={bandNames}
              label="Calibration in the last 15 minutes by time left: predicted chance that the team with the ball wins against how often it won, by decile"
              domain={[0, 1]} digits={2} />
            <p className="mh-note">Last 15 minutes, by time left. Away from the dashed line means miscalibrated.</p>
          </div>
        </div>
        <div className="mh-table-wrap">
          <table className="mh-table compact ig-alerts">
            <caption className="ig-alert-title">{cal.alerts.length} of {cal.decilesChecked} late-game deciles are off by more than 3 points</caption>
            <thead>
              <tr>
                <th scope="col">Time left</th>
                <th scope="col" className="num">Decile</th>
                <th scope="col" className="num">Plays</th>
                <th scope="col" className="num">Predicted</th>
                <th scope="col" className="num">Won</th>
                <th scope="col" className="num">Won − predicted</th>
              </tr>
            </thead>
            <tbody>
              {cal.alerts.map((a) => (
                <tr key={`${a.band}-${a.decile}`}>
                  <th scope="row">{a.label}</th>
                  <td className="num">{a.decile}</td>
                  <td className="num">{a.n.toLocaleString("en-US")}</td>
                  <td className="num">{pct(a.pred, 1)}</td>
                  <td className="num">{pct(a.actual, 1)}</td>
                  <td className="num hl">{signed(a.diff * 100, 1)} pts</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mh-note">{cal.alertRule}. The worst of them are in the last two minutes, where the model underrates the team
          with the ball: plays it rates at 65% were won about 79% of the time. Over the whole game it is well calibrated.</p>
      </Section>

      {bySeason.length > 0 && (
        <Section id="by-season" kicker="Walk-forward, season by season" title="Log loss by season">
          <SeriesChart rows={bySeason} x="season" label="Log loss by test season: model, formula with pre-game chance, nflverse wp and nflverse vegas_wp"
            series={[{ key: "model", name: "Model" }, { key: "formulaPrior", name: "Formula + pre-game chance" },
              { key: "nflverse", name: "nflverse wp" }, { key: "vegas", name: "nflverse vegas_wp" }]} />
          <p className="mh-note">Lower is better. The model sits below the formula and nflverse&apos;s wp and above vegas_wp in
            every season. 2022 and 2025 were hard years for every model.</p>
        </Section>
      )}

      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n.toLocaleString("en-US")} plays in ${p.games ?? 0} games`}
        title="Graded on games it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{num(p.metrics.logLoss)}</span>
              <span className="mh-stat-label">Model log loss ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.references.nflverse?.logLoss)}</span>
              <span className="mh-stat-label">nflverse wp</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.references.vegas?.logLoss)}</span>
              <span className="mh-stat-label">nflverse vegas_wp</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.references.formulaPrior?.logLoss)}</span>
              <span className="mh-stat-label">Formula + prior</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsNflverse} label="nflverse wp" unit="log loss" />
            <IntervalPlot ci={p.vsVegas} label="nflverse vegas_wp" unit="log loss" />
          </div>
        </div>
        <p className="mh-note">
          {p.n === 0
            ? `Frozen ahead of week 16: grading starts with games after ${shortDate(p.cutoffUtc)}. No play after that is in the published data yet; this section fills in as weeks are added.`
            : `${p.note} Plays are resampled by game.`}
        </p>
        {p.weekly.length > 0 && (
          <WeeklyTable rows={p.weekly} series={[{ key: "model", name: "Model" }, { key: "nflverse", name: "nflverse wp" }, { key: "vegas", name: "vegas_wp" }]} />
        )}
      </Section>
    </>
  );
}
