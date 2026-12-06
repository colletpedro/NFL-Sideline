import { num, shortDate, signed, SIGNAL_LABEL, type FgDetail, type KickerLine } from "../../services/modelHub";
import { CalibrationChart, IntervalPlot, Section, SeriesChart, TeamTag, WeeklyTable } from "./parts";

/** FGOE with its 90% interval on a shared horizontal scale centered on zero. */
export function FgoeBar({ k, span }: { k: KickerLine; span: number }) {
  const at = (v: number) => `${50 + (Math.max(-span, Math.min(span, v)) / span) * 50}%`;
  return (
    <span className={`fg-bar ${k.signal}`} aria-hidden="true">
      <span className="fg-bar-axis" />
      <span className="fg-bar-ci" style={{ left: at(k.fgoeLow90), right: `calc(100% - ${at(k.fgoeHigh90)})` }} />
      <span className="fg-bar-dot" style={{ left: at(k.fgoe) }} />
    </span>
  );
}

export function SignalTag({ k }: { k: KickerLine }) {
  return <span className={`fg-signal ${k.signal}`}>{SIGNAL_LABEL[k.signal]}</span>;
}

function KickerTable({ d }: { d: FgDetail }) {
  const rows = d.kickers.rows;
  const span = Math.max(1, ...rows.map((r) => Math.max(Math.abs(r.fgoeLow90), Math.abs(r.fgoeHigh90))));
  return (
    <div className="mh-table-wrap">
      <table className="mh-table fg-kickers">
        <thead>
          <tr>
            <th scope="col">Kicker</th>
            <th scope="col" className="num">Made / tried</th>
            <th scope="col" className="num">Expected</th>
            <th scope="col" className="num">FGOE</th>
            <th scope="col" className="fg-bar-col">90% interval</th>
            <th scope="col">Reading</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.kickerId}>
              <th scope="row">
                <span className="mh-matchup">
                  {r.teams.map((t) => <TeamTag key={t} team={t} />)} <span>{r.kicker}</span>
                </span>
              </th>
              <td className="num">{r.made}/{r.attempts}</td>
              <td className="num">{num(r.expected, 1)}</td>
              <td className="num hl">{signed(r.fgoe, 1)}</td>
              <td className="fg-bar-col">
                <FgoeBar k={r} span={span} />
                <span className="mh-sub">{signed(r.fgoeLow90, 1)} to {signed(r.fgoeHigh90, 1)}</span>
              </td>
              <td><SignalTag k={r} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function FgPanels({ d }: { d: FgDetail }) {
  const p = d.prospective;
  const ref = d.backtest.reference;
  const k = d.kickers;
  const curve = d.curve.points.map((c) => ({ ...c, mid: Math.round((c.from + c.to) / 2) }));
  return (
    <>
      <Section id="kickers" kicker={`${k.season} · through week ${k.throughWeek}`} title="Field goals over expected"
        aside={<span className="mh-aside-note">Made minus what an average kicker makes from the same spots</span>}>
        <KickerTable d={d} />
        <p className="mh-note">Every expected value here is out of sample: {k.season} kicks are scored by a model trained only
          on earlier seasons. A kicker gets a reading after {k.minSignalAttempts} attempts, and only when the {k.interval} interval
          excludes zero; most stay "can't tell yet", because a season is 20 to 35 kicks. The model runs a little low since 2020
          (see limitations), so the whole table leans slightly positive.</p>
      </Section>

      <Section id="curve" kicker={`Backtest kicks ${d.curve.seasons[0]}–${d.curve.seasons[1]}`} title="Make rate by distance"
        aside={<span className="mh-aside-note">5-yard bins; model = walk-forward prediction for each kick</span>}>
        <SeriesChart rows={curve} x="mid" yDigits={2} yDomain={[0, 1]}
          label="Field goal make rate by distance: actual, model and nflverse, on backtest kicks"
          xFormat={(v) => `${v} yds`}
          series={[{ key: "model", name: "Model" }, { key: "actual", name: "Actual" }, { key: "nflverse", name: "nflverse" }]} />
        <p className="mh-note">Inside 30 yards nearly everything goes in; past 40 the make rate falls fast. From 50 yards out the model sits below the actual rate: today's kickers are better from long range than the
          earlier seasons each prediction learned from.</p>
      </Section>

      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n.toLocaleString("en-US")} kicks in ${p.games ?? 0} games`}
        title="Graded on kicks it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{num(p.metrics.logLoss)}</span>
              <span className="mh-stat-label">Model log loss ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.references.nflverse?.logLoss)}</span>
              <span className="mh-stat-label">nflverse fg_prob</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.metrics.made ?? 0}</span>
              <span className="mh-stat-label">Made</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(p.metrics.expected, 1)}</span>
              <span className="mh-stat-label">Model expected</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsNflverse} label="nflverse fg_prob" unit="log loss" />
          </div>
        </div>
        <p className="mh-note">
          {p.n === 0
            ? `Frozen on ${shortDate(p.cutoffUtc)}, before week 13. No kick after the freeze is in the published data yet; this section fills in as weeks are added.`
            : `${p.note} Kicks are resampled by game.`}
        </p>
        {p.weekly.length > 0 && (
          <WeeklyTable rows={p.weekly} series={[{ key: "model", name: "Model" }, { key: "nflverse", name: "nflverse" }]} />
        )}
      </Section>

      {d.backtest.calibration && (
        <Section id="calibration" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]}`} title="Calibration">
          <CalibrationChart curves={d.backtest.calibration} names={{ model: "Model" }}
            label="Calibration: predicted make probability against the actual make rate, by decile"
            domain={[0.3, 1]} digits={2} />
          <p className="mh-note">Each dot is a tenth of the backtest kicks, sorted by predicted make probability. Dots above the
            dashed line mean the kicks went in more often than predicted.</p>
        </Section>
      )}

      {ref && (
        <Section id="reference" kicker="Reference, not a contest" title="Next to nflverse's own field goal model">
          <div className="mh-score">
            <div className="mh-score-main">
              <p className="mh-stat"><span className="mh-stat-num">{num(ref.modelLogLoss)}</span>
                <span className="mh-stat-label">Model log loss, walk-forward</span></p>
              <p className="mh-stat ref"><span className="mh-stat-num">{num(ref.logLoss)}</span>
                <span className="mh-stat-label">{ref.label}</span></p>
            </div>
          </div>
          <p className="mh-note">Same {ref.n.toLocaleString("en-US")} backtest kicks. {ref.note} The fair comparison is the
            graded section above, on kicks neither model had seen.</p>
        </Section>
      )}
    </>
  );
}
