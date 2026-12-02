import { gameDate, kickoffLabel, modelSideWon, pct, signed, shortDate, type WpDetail, type WpGame } from "../../services/modelHub";
import { CalibrationChart, IntervalPlot, Section, SeriesChart, TeamTag } from "./parts";

/** Home-win probability on a 0–100 track: model (filled) and market (ring), never a "pick". */
export function ProbTrack({ game }: { game: WpGame }) {
  const m = game.pHomeModel;
  const k = game.pHomeMarket;
  return (
    <div className="mh-track" aria-hidden="true">
      <span className="mh-track-mid" />
      {m !== null && k !== null && (
        <span className="mh-track-gap" style={{ left: `${Math.min(m, k) * 100}%`, width: `${Math.abs(m - k) * 100}%` }} />
      )}
      {k !== null && <span className="mh-track-market" style={{ left: `${k * 100}%` }} />}
      {m !== null && <span className="mh-track-model" style={{ left: `${m * 100}%` }} />}
    </div>
  );
}

export function WpGameRow({ game, threshold }: { game: WpGame; threshold: number }) {
  const done = game.homeScore !== null && game.awayScore !== null;
  const side = done ? modelSideWon(game.pHomeModel, game.homeWon) : null;
  const label = `${game.away} at ${game.home}: model ${pct(game.pHomeModel)} home win, market ${
    game.pHomeMarket === null ? "unavailable" : pct(game.pHomeMarket)}`;
  return (
    <li className={`mh-wp-row ${game.largeGap ? "gap" : ""}`} aria-label={label}>
      <div className="mh-wp-teams">
        <TeamTag team={game.away} strong={done && game.homeWon === false} />
        <span className="mh-at">{game.neutral ? "vs" : "@"}</span>
        <TeamTag team={game.home} strong={done && game.homeWon === true} />
        <span className="mh-wp-when">
          {done ? `${game.awayScore}–${game.homeScore} · ${gameDate(game.kickoffUtc)}` : kickoffLabel(game.kickoffUtc)}
        </span>
      </div>
      <div className="mh-wp-probs">
        <span className="mh-wp-p model"><b>{pct(game.pHomeModel)}</b> model</span>
        <ProbTrack game={game} />
        <span className="mh-wp-p mkt">
          <b>{game.pHomeMarket === null ? "—" : pct(game.pHomeMarket)}</b> market
        </span>
      </div>
      <div className="mh-wp-gap">
        {game.modelMinusMarketPp === null ? (
          <span className="mh-muted">No valid market</span>
        ) : (
          <>
            <span className="mh-gap-num">
              {signed(game.modelMinusMarketPp, 0)} pp <span className="mh-gap-what">model − market</span>
            </span>
            {Math.abs(game.modelMinusMarketPp) > threshold && <span className="mh-gap-flag">Likely info the model lacks</span>}
          </>
        )}
        {done && side !== null && (
          <span className={`mh-outcome ${side ? "hit" : "miss"}`}>{side ? "Model side won" : "Model side lost"}</span>
        )}
      </div>
    </li>
  );
}

export function WpBoard({ games, threshold, notice }: { games: WpGame[]; threshold: number; notice: string }) {
  return (
    <>
      <div className="mh-legend" aria-hidden="true">
        <span><i className="mh-key model" /> Model</span>
        <span><i className="mh-key mkt" /> Market, vig removed</span>
        <span>Track = home win probability, 0–100%</span>
      </div>
      <ul className="mh-wp-list">
        {games.map((g) => <WpGameRow key={g.gameId} game={g} threshold={threshold} />)}
      </ul>
      <p className="mh-notice" role="note">{notice}</p>
    </>
  );
}

export function WpPanels({ d }: { d: WpDetail }) {
  const p = d.prospective;
  const bySeason = d.backtest.bySeason ?? [];
  return (
    <>
      <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)} · ${p.n} games`} title="Graded on games it had never seen">
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{p.metrics.logLoss?.toFixed(3) ?? "—"}</span>
              <span className="mh-stat-label">Model log loss ↓</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.market?.logLoss?.toFixed(3) ?? "—"}</span>
              <span className="mh-stat-label">Market</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.references.coin?.logLoss?.toFixed(3) ?? "—"}</span>
              <span className="mh-stat-label">Coin flip</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{p.metrics.hits ?? "—"}/{p.n}</span>
              <span className="mh-stat-label">Model side won</span></p>
          </div>
          <div className="mh-score-ci">
            <IntervalPlot ci={p.vsMarket} label="market" unit="log loss" />
            <IntervalPlot ci={p.vsCoin} label="coin flip" unit="log loss" />
          </div>
        </div>
        <p className="mh-note">{p.note}</p>
      </Section>

      {d.upcoming && d.upcoming.games.length > 0 && (
        <Section id="next-week" kicker={`${d.upcoming.season} · Week ${d.upcoming.week}`} title="Next week, model next to market">
          <WpBoard games={d.upcoming.games} threshold={d.largeGapThresholdPp} notice={d.marketNotice} />
          <p className="mh-note">For upcoming games the market is the latest moneyline at publication, not the closing line.</p>
        </Section>
      )}

      <Section id="graded-games" kicker="Every prospective game" title="What happened">
        <WpBoard games={[...p.games].reverse()} threshold={d.largeGapThresholdPp} notice={d.marketNotice} />
      </Section>

      <div className="mh-grid-2">
        {d.backtest.calibration && (
          <Section id="calibration" kicker={`Backtest ${d.backtest.testSeasons[0]}–${d.backtest.testSeasons[1]}`} title="Calibration">
            <CalibrationChart curves={d.backtest.calibration} names={{ model: "Model", market: "Market" }}
              label="Calibration: predicted home win probability against observed home win rate, by decile"
              domain={[0, 1]} digits={2} />
            <p className="mh-note">Each dot is a tenth of the test games. On the dashed line, a 70% forecast wins 70% of the time.</p>
          </Section>
        )}
        {bySeason.length > 0 && (
          <Section id="by-season" kicker="Walk-forward, week by week" title="Log loss by season">
            <SeriesChart rows={bySeason} x="season" label="Log loss by test season for model, market and coin flip"
              series={[{ key: "model", name: "Model" }, { key: "market", name: "Market" }, { key: "coin", name: "Coin" }]} />
            <p className="mh-note">Lower is better. The market sees injuries and late news; the model only sees results and form.</p>
          </Section>
        )}
      </div>
    </>
  );
}
