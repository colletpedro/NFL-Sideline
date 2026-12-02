import type { CSSProperties } from "react";
import { gameDate, kickoffLabel, num, shortDate, signed, type RatingsDetail, type RatingsGame } from "../../services/modelHub";
import { IntervalPlot, Section, SeriesChart, TeamTag } from "./parts";

function Ranking({ d }: { d: RatingsDetail }) {
  const teams = d.ranking.teams;
  const max = Math.max(...teams.map((t) => Math.abs(t.rating)), 1);
  return (
    <ol className="mh-rank" style={{ "--rank-rows": Math.ceil(teams.length / 2) } as CSSProperties}>
      {teams.map((t) => {
        const move = t.ratingAtFreeze === null ? null : t.rating - t.ratingAtFreeze;
        const w = (Math.abs(t.rating) / max) * 50;
        return (
          <li key={t.team} className="mh-rank-row">
            <span className="mh-rank-n">{String(t.rank).padStart(2, "0")}</span>
            <TeamTag team={t.team} strong />
            <span className="mh-rank-rec">{t.wins}–{t.losses}{t.ties ? `–${t.ties}` : ""}</span>
            <span className="mh-rank-bar" aria-hidden="true">
              <span className="mh-rank-axis" />
              <span className={`mh-rank-fill ${t.rating >= 0 ? "pos" : "neg"}`}
                style={t.rating >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }} />
            </span>
            <span className="mh-rank-val">{signed(t.rating, 1)}</span>
            <span className={`mh-rank-move ${move === null ? "" : move > 0.05 ? "up" : move < -0.05 ? "down" : ""}`}>
              {move === null ? "—" : `${signed(move, 1)} since freeze`}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function MarginRow({ g }: { g: RatingsGame }) {
  const done = g.actualMargin !== null;
  const err = done && g.predMargin !== null ? Math.abs(g.actualMargin! - g.predMargin) : null;
  const sErr = done && g.spread !== null ? Math.abs(g.actualMargin! - g.spread) : null;
  return (
    <tr>
      <th scope="row">
        <span className="mh-matchup">
          <TeamTag team={g.away} /> <span className="mh-at">{g.neutral ? "vs" : "@"}</span> <TeamTag team={g.home} />
        </span>
        <span className="mh-sub">{done ? `${g.awayScore}–${g.homeScore} · ${gameDate(g.kickoffUtc)}` : kickoffLabel(g.kickoffUtc)}</span>
      </th>
      <td className="num hl">{signed(g.predMargin, 1)}</td>
      <td className="num">{signed(g.spread, 1)}</td>
      {done && <td className="num">{signed(g.actualMargin, 0)}</td>}
      {done && (
        <td className="num">
          <span className={err !== null && sErr !== null && err < sErr ? "mh-closer" : ""}>{num(err, 1)}</span>
          <span className="mh-sub"> / {num(sErr, 1)}</span>
        </td>
      )}
    </tr>
  );
}

function MarginTable({ games, done }: { games: RatingsGame[]; done: boolean }) {
  return (
    <div className="mh-table-wrap">
      <table className="mh-table">
        <thead>
          <tr>
            <th scope="col">Game</th>
            <th scope="col" className="num">Model margin</th>
            <th scope="col" className="num">Market (home +)</th>
            {done && <th scope="col" className="num">Actual</th>}
            {done && <th scope="col" className="num">Miss: model / market</th>}
          </tr>
        </thead>
        <tbody>{games.map((g) => <MarginRow key={g.gameId} g={g} />)}</tbody>
      </table>
    </div>
  );
}

export function RatingsPanels({ d }: { d: RatingsDetail }) {
  const p = d.prospective;
  return (
    <>
      <Section id="ranking" kicker={`${d.ranking.season} · through ${gameDate(d.ranking.asOfUtc)}`} title="Power ranking, in points"
        aside={<span className="mh-aside-note">Rating = points better than an average team on a neutral field</span>}>
        <Ranking d={d} />
        <p className="mh-note">{d.ranking.note}</p>
      </Section>

      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n} games`} title="Graded on games it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{p.metrics.rmse?.toFixed(2) ?? "—"}</span>
              <span className="mh-stat-label">Model RMSE, points ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.market?.rmse?.toFixed(2) ?? "—"}</span>
              <span className="mh-stat-label">Closing spread</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.zero?.rmse?.toFixed(2) ?? "—"}</span>
              <span className="mh-stat-label">Pick'em (0)</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.metrics.hits ?? "—"}/{p.n}</span>
              <span className="mh-stat-label">Right winner</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsMarket} label="closing spread" unit="pts RMSE" digits={2} />
            <IntervalPlot ci={p.vsZero} label="pick'em" unit="pts RMSE" digits={2} />
          </div>
        </div>
        <p className="mh-note">{p.note}</p>
      </Section>

      {d.upcoming && d.upcoming.games.length > 0 && (
        <Section id="next-week" kicker={`${d.upcoming.season} · Week ${d.upcoming.week}`} title="Expected home margin">
          <MarginTable games={d.upcoming.games} done={false} />
          <p className="mh-note">Positive = home team by that many points; the market column uses the same sign (the
            spread from the home side's view, latest line at publication). These margins come from the frozen champion,
            the ratings at the freeze, not the updated ranking above, so they ignore results since the freeze: that keeps
            them the same model being graded.</p>
        </Section>
      )}

      <Section id="graded-games" kicker="Every prospective game" title="Predicted margin against the final score">
        <MarginTable games={[...p.games].reverse()} done />
      </Section>

      {d.backtest.bySeason && (
        <Section id="by-season" kicker="Walk-forward, week by week" title="Margin RMSE by season">
          <SeriesChart rows={d.backtest.bySeason} x="season" yDigits={2}
            label="Margin RMSE by test season for model, closing spread and pick'em"
            series={[{ key: "model", name: "Model" }, { key: "market", name: "Spread" }, { key: "zero", name: "Pick'em" }]} />
          <p className="mh-note">An NFL margin has a standard deviation near 14 points, so even the market misses by about 13.</p>
        </Section>
      )}
    </>
  );
}
