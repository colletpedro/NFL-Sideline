import { shortDate, type EpDetail } from "../../services/modelHub";
import { CalibrationChart, IntervalPlot, Section, SeriesChart, WeeklyTable } from "./parts";

export function EpPanels({ d }: { d: EpDetail }) {
  const p = d.prospective;
  return (
    <>
      <Section id="curve" kicker={`${d.curve.season} · ${d.curve.situation}`} title="What a first down is worth"
        aside={<span className="mh-aside-note">Average expected points on {d.curve.season} first-and-10 plays, by field zone</span>}>
        <SeriesChart rows={d.curve.points} x="yardsToGoal" yDigits={2}
          label="Expected points on first and 10 by yards to the end zone, model and nflverse"
          xFormat={(v) => `${v} yds`}
          series={[{ key: "model", name: "Model" }, { key: "nflverse", name: "nflverse" }]} />
        <p className="mh-note">Near the goal line a first down is worth almost a touchdown; backed up at your own 5 it is worth
          about nothing, because the next score is as likely to be the opponent's.</p>
      </Section>

      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n.toLocaleString("en-US")} plays in ${p.games} games`}
        title="Graded on plays it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{p.metrics.logLoss?.toFixed(3) ?? "—"}</span>
              <span className="mh-stat-label">Model log loss ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.nflverse?.logLoss?.toFixed(3) ?? "—"}</span>
              <span className="mh-stat-label">nflverse EP</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.metrics.epBias?.toFixed(2) ?? "—"}</span>
              <span className="mh-stat-label">Model bias, points</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.nflverse?.epBias?.toFixed(2) ?? "—"}</span>
              <span className="mh-stat-label">nflverse bias</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsNflverse} label="nflverse EP" unit="log loss" />
          </div>
        </div>
        <p className="mh-note">{p.note} Plays are resampled by game, since plays in the same game are not independent.</p>
        <WeeklyTable rows={p.weekly} series={[{ key: "model", name: "Model" }, { key: "nflverse", name: "nflverse" }]} />
      </Section>

      {d.backtest.calibration && (
        <Section id="calibration" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]}`} title="Calibration">
          <CalibrationChart curves={d.backtest.calibration} names={{ model: "Model", nflverse: "nflverse" }}
            label="Calibration: predicted expected points against the average next score, by decile"
            domain={[-3, 6]} digits={0} />
          <p className="mh-note">Each dot is a tenth of the test plays, sorted by predicted EP. On the dashed line, plays
            predicted at +3 really were followed by +3 points on average.</p>
        </Section>
      )}
    </>
  );
}
