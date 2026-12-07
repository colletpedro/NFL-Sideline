import {
  ACTION_LABEL,
  fieldSpot,
  num,
  pct,
  shortDate,
  signed,
  type FourthAction,
  type FourthCell,
  type FourthDetail,
} from "../../services/modelHub";
import { CalibrationChart, IntervalPlot, Section, SeriesChart, TeamTag, WeeklyTable } from "./parts";

const ACTIONS: FourthAction[] = ["go", "fg", "punt"];
const SHORT: Record<FourthAction, string> = { go: "Go", fg: "FG", punt: "Punt" };
const LETTER: Record<FourthAction, string> = { go: "G", fg: "F", punt: "P" };

function cellTitle(c: FourthCell, close: boolean): string {
  const v = (a: FourthAction) => (c[a] === null ? "not an option" : signed(c[a], 2));
  return `4th & ${c.toGo} at ${fieldSpot(c.yardsToGoal)}: ${ACTION_LABEL[c.recommended]}${close ? " (close call)" : ""}. `
    + `Go ${v("go")}, field goal ${v("fg")}, punt ${v("punt")}; converts ${pct(c.pConvert)}.`;
}

function DecisionMap({ d }: { d: FourthDetail }) {
  const m = d.map;
  const rows = [...new Set(m.cells.map((c) => c.yardsToGoal))].sort((a, b) => b - a);
  const cols = [...new Set(m.cells.map((c) => c.toGo))].sort((a, b) => a - b);
  const at = new Map(m.cells.map((c) => [`${c.yardsToGoal}:${c.toGo}`, c]));
  return (
    <>
      <div className="fd-legend" aria-hidden="true">
        {ACTIONS.map((a) => <span key={a} className={`fd-key ${a}`}><i />{ACTION_LABEL[a]}</span>)}
        <span className="fd-key close"><i />Faded: close call, under {m.closeMargin} point</span>
      </div>
      <div className="mh-table-wrap">
        <table className="fd-map">
          <caption className="fd-caption">Recommended play on fourth down by field position (rows) and yards to go (columns)</caption>
          <thead>
            <tr>
              <th scope="col" className="fd-corner">Ball on</th>
              {cols.map((c) => <th scope="col" key={c}>{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((y) => (
              <tr key={y}>
                <th scope="row">{fieldSpot(y)}</th>
                {cols.map((t) => {
                  const c = at.get(`${y}:${t}`);
                  if (!c) return <td key={t} className="fd-empty" />;
                  const close = c.margin !== null && c.margin < m.closeMargin;
                  return (
                    <td key={t} className={`fd-cell ${c.recommended}${close ? " close" : ""}`} title={cellTitle(c, close)}>
                      <span className="fd-cell-label" aria-hidden="true"><span className="fd-long">{SHORT[c.recommended]}</span><span className="fd-short">{LETTER[c.recommended]}</span></span>
                      <span className="fd-sr">{cellTitle(c, close)}</span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mh-note">Situation: {m.state}. Columns are yards to go, rows are where the ball is. Hover or focus a cell for the
        value of each option.</p>
    </>
  );
}

function RealityTable({ d }: { d: FourthDetail }) {
  return (
    <div className="mh-table-wrap">
      <table className="mh-table">
        <thead>
          <tr>
            <th scope="col">What the team chose</th>
            <th scope="col" className="num">Plays</th>
            <th scope="col" className="num">Predicted</th>
            <th scope="col" className="num">Actual</th>
            <th scope="col" className="num">Actual − predicted</th>
            <th scope="col" className="num">95% interval</th>
          </tr>
        </thead>
        <tbody>
          {d.reality.rows.map((r) => (
            <tr key={r.action} className={r.action === "all" ? "fd-total" : undefined}>
              <th scope="row">{r.label}</th>
              <td className="num">{r.n.toLocaleString("en-US")}</td>
              <td className="num">{signed(r.predicted, 2)}</td>
              <td className="num">{signed(r.realized, 2)}</td>
              <td className="num hl">{signed(r.bias, 2)}</td>
              <td className="num">{signed(r.lo, 2)} to {signed(r.hi, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TeamTable({ d }: { d: FourthDetail }) {
  return (
    <div className="mh-table-wrap">
      <table className="mh-table fd-teams">
        <thead>
          <tr>
            <th scope="col">Team</th>
            <th scope="col" className="num">4th downs</th>
            <th scope="col" className="num">Went for it</th>
            <th scope="col" className="num">Clear misses</th>
            <th scope="col" className="num">Points left</th>
            <th scope="col" className="num">Per game</th>
          </tr>
        </thead>
        <tbody>
          {d.teams.rows.map((r) => (
            <tr key={r.team}>
              <th scope="row"><TeamTag team={r.team} /></th>
              <td className="num">{r.fourthDowns}</td>
              <td className="num">{r.wentForIt}</td>
              <td className="num">{r.clearMisses}</td>
              <td className="num hl">{num(r.pointsLeft, 1)}</td>
              <td className="num">{num(r.perGame, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CallsTable({ d }: { d: FourthDetail }) {
  return (
    <div className="mh-table-wrap">
      <table className="mh-table fd-calls">
        <thead>
          <tr>
            <th scope="col">Week</th>
            <th scope="col">Team</th>
            <th scope="col">Situation</th>
            <th scope="col">Chose</th>
            <th scope="col">Model</th>
            <th scope="col" className="num">Go</th>
            <th scope="col" className="num">FG</th>
            <th scope="col" className="num">Punt</th>
            <th scope="col" className="num">Points left</th>
          </tr>
        </thead>
        <tbody>
          {d.calls.rows.map((c) => (
            <tr key={`${c.gameId}-${c.quarter}-${c.yardsToGoal}-${c.toGo}`}>
              <td>W{String(c.week).padStart(2, "0")}</td>
              <th scope="row"><span className="mh-matchup"><TeamTag team={c.team} /> <span className="mh-sub">vs {c.opponent}</span></span></th>
              <td>Q{c.quarter} · 4th &amp; {c.toGo} at {fieldSpot(c.yardsToGoal)}
                <span className="mh-sub">converts {pct(c.pConvert)}</span></td>
              <td><span className={`fd-tag ${c.chosen}`}>{ACTION_LABEL[c.chosen]}</span></td>
              <td><span className={`fd-tag ${c.recommended}`}>{ACTION_LABEL[c.recommended]}</span></td>
              <td className="num">{signed(c.go, 2)}</td>
              <td className="num">{signed(c.fg, 2)}</td>
              <td className="num">{signed(c.punt, 2)}</td>
              <td className="num hl">{num(c.pointsLeft, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function FourthPanels({ d }: { d: FourthDetail }) {
  const p = d.prospective;
  const first = d.trend[0];
  const last = d.trend[d.trend.length - 1];
  const trend = d.trend.map((r) => ({ season: r.season, model: r.wentForIt }));
  return (
    <>
      <Section id="map" kicker={`${d.map.season} · standard situation`} title="What the numbers say to do"
        aside={<span className="mh-aside-note">Each option in expected points of the next score in the half</span>}>
        <DecisionMap d={d} />
      </Section>

      <Section id="reality" kicker={`Seasons ${d.reality.seasons[0]}–${d.reality.seasons[1]} · walk-forward`}
        title="Checked against what happened">
        <RealityTable d={d} />
        <p className="mh-note">Nobody can see what a punt would have scored on a play where the team went for it, so the check is
          on the choices teams actually made: the predicted value of that choice against the points that followed.{" "}
          {d.reality.rows.every((r) => r.lo <= 0 && r.hi >= 0)
            ? "Every interval covers zero: no option is systematically over- or under-valued."
            : "An interval that excludes zero means that option is systematically over- or under-valued."}{" "}
          The last 10 minutes of the 4th quarter and overtime are left out, because there the score matters more than points.</p>
      </Section>

      {first && last && (
        <Section id="trend" kicker={`${first.season}–${last.season}`} title="Coaches are listening, slowly"
          aside={<span className="mh-aside-note">Share of clear "go for it" spots where the team went for it</span>}>
          <SeriesChart rows={trend} x="season" yDigits={2} yDomain={[0, 1]}
            label="Share of clear go-for-it situations where teams went for it, by season"
            series={[{ key: "model", name: "Went for it when the numbers clearly said go" }]} />
          <p className="mh-note">In {first.season}, teams went for it in {pct(first.wentForIt)} of the {first.goClear.toLocaleString("en-US")} spots
            where going was worth at least half a point more; in {last.season} it is {pct(last.wentForIt)}. Each season is
            scored with a conversion model trained only on earlier seasons.</p>
        </Section>
      )}

      <Section id="teams" kicker={`${d.teams.season} · through week ${d.teams.throughWeek}`} title="Points left on the table"
        aside={<span className="mh-aside-note">Best option minus the chosen one, summed; fewest first</span>}>
        <TeamTable d={d} />
        <p className="mh-note">A clear miss is a choice at least half a point worse than the best option. Close calls count toward
          points left but never as misses. End-of-game plays are excluded.</p>
      </Section>

      <Section id="calls" kicker={`${d.calls.season} · biggest gaps`} title="The calls that cost the most">
        <CallsTable d={d} />
        <p className="mh-note">Values are expected points of the next score for the team with the ball. These describe past
          decisions with an average-team model; the coach knew things it does not.</p>
      </Section>

      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n.toLocaleString("en-US")} attempts in ${p.games ?? 0} games`}
        title="Graded on fourth downs it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{num(p.metrics.logLoss)}</span>
              <span className="mh-stat-label">Conversion log loss ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.references.ydstogo_table?.logLoss)}</span>
              <span className="mh-stat-label">Yards-to-go table</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.metrics.converted ?? 0}</span>
              <span className="mh-stat-label">Converted</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.metrics.expected, 1)}</span>
              <span className="mh-stat-label">Model expected</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsTable} label="yards-to-go table" unit="log loss" />
          </div>
        </div>
        <p className="mh-note">
          {p.n === 0
            ? `Frozen ahead of week 15: grading starts with games after ${shortDate(p.cutoffUtc)}. No fourth down after that is in the published data yet; this section fills in as weeks are added.`
            : `${p.note} Attempts are resampled by game.`}
        </p>
        {p.weekly.length > 0 && (
          <WeeklyTable rows={p.weekly} series={[{ key: "model", name: "Model" }, { key: "table", name: "Yards-to-go table" }]} />
        )}
      </Section>

      {d.backtest.calibration && (
        <Section id="calibration" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]}`} title="Conversion calibration">
          <CalibrationChart curves={d.backtest.calibration} names={{ model: "Model" }}
            label="Calibration: predicted conversion probability against the actual conversion rate, by decile"
            domain={[0, 1]} digits={2} />
          <p className="mh-note">Each dot is a tenth of the fourth-down attempts in the backtest, sorted by predicted chance of
            converting. {d.sensitivity.note}</p>
        </Section>
      )}
    </>
  );
}
