import { gameDate, kickoffLabel, modelSideWon, shortDate, type WpDetail, type WpGame } from "../../services/modelHub";
import { CalibrationChart, IntervalPlot, Section, SeriesChart, TeamTag } from "./parts";

/** Rounded chances that always add up to 100 for the two teams. */
function split(pHome: number): { home: number; away: number } {
  const home = Math.round(pHome * 100);
  return { home, away: 100 - home };
}

/** One labelled bar: away team's chance on the left, home team's on the right. */
function ChanceBar({ label, sub, kind, game, p }: {
  label: string; sub: string; kind: "model" | "market"; game: WpGame; p: number | null;
}) {
  if (p === null) {
    return (
      <div className="mh-chance none">
        <span className="mh-chance-label">{label}<small>{sub}</small></span>
        <span className="mh-chance-empty">No valid market line for this game</span>
      </div>
    );
  }
  const s = split(p);
  const lead = s.home === s.away ? "even" : s.home > s.away ? "home" : "away";
  return (
    <div className={`mh-chance ${kind} lead-${lead}`}>
      <span className="mh-chance-label">{label}<small>{sub}</small></span>
      <span className="mh-chance-n away"><em>{game.away}</em>{s.away}%</span>
      <span className="mh-chance-bar" aria-hidden="true">
        <span className="away" style={{ width: `${s.away}%` }} />
        <span className="home" style={{ width: `${s.home}%` }} />
      </span>
      <span className="mh-chance-n home">{s.home}%<em>{game.home}</em></span>
    </div>
  );
}

/** Plain-language comparison of the two forecasts. Never framed as an edge or a bet. */
function Comparison({ game, threshold }: { game: WpGame; threshold: number }) {
  if (game.pHomeModel === null || game.pHomeMarket === null) {
    return <p className="mh-compare">Without a market line there is nothing to compare the model with.</p>;
  }
  const m = split(game.pHomeModel);
  const k = split(game.pHomeMarket);
  const diff = m.home - k.home;
  if (diff === 0) {
    return <p className="mh-compare">Model and market agree on this game.</p>;
  }
  const team = diff > 0 ? game.home : game.away;
  const mt = diff > 0 ? m.home : m.away;
  const kt = diff > 0 ? k.home : k.away;
  const big = Math.abs(game.modelMinusMarketPp ?? diff) > threshold;
  return (
    <div className="mh-compare">
      <p>
        The model gives <b>{team}</b> a <b>{mt}%</b> chance; the market, <b>{kt}%</b>.{" "}
        <span className="mh-compare-diff">That is {Math.abs(diff)} {Math.abs(diff) === 1 ? "point" : "points"} more for {team}.</span>
      </p>
      {big && (
        <p className="mh-compare-big">
          <span className="mh-gap-flag">Big difference</span>
          Gaps this big usually mean the market knows something the model can&apos;t see, such as injuries or lineup news.
        </p>
      )}
    </div>
  );
}

function Outcome({ game }: { game: WpGame }) {
  const side = modelSideWon(game.pHomeModel, game.homeWon);
  const winner = game.homeWon ? game.home : game.away;
  return (
    <p className="mh-result">
      <span className="mh-result-score">Final · {game.away} {game.awayScore}, {game.home} {game.homeScore}</span>
      {side === null ? (
        <span className="mh-outcome">The model saw it as a toss-up</span>
      ) : (
        <span className={`mh-outcome ${side ? "hit" : "miss"}`}>
          {side ? `The model's favorite, ${winner}, won` : `The model's favorite lost; ${winner} won`}
        </span>
      )}
    </p>
  );
}

function chanceText(game: WpGame, p: number | null): string {
  if (p === null) return "unavailable";
  const s = split(p);
  return `${game.away} ${s.away}%, ${game.home} ${s.home}%`;
}

export function WpGameRow({ game, threshold }: { game: WpGame; threshold: number }) {
  const done = game.homeScore !== null && game.awayScore !== null;
  const label = `${game.away} ${game.neutral ? "vs" : "at"} ${game.home}. Chance to win, model: ${chanceText(game, game.pHomeModel)}; market: ${chanceText(game, game.pHomeMarket)}`;
  return (
    <li className={`mh-wp-row ${game.largeGap ? "gap" : ""}`} aria-label={label}>
      <div className="mh-wp-head">
        <span className="mh-wp-side away">
          <TeamTag team={game.away} strong={!done || game.homeWon === false} />
        </span>
        <span className="mh-at">{game.neutral ? "vs" : "@"}</span>
        <span className="mh-wp-side home">
          <TeamTag team={game.home} strong={!done || game.homeWon === true} />
        </span>
        <span className="mh-wp-when">{done ? gameDate(game.kickoffUtc) : kickoffLabel(game.kickoffUtc)}</span>
      </div>
      <div className="mh-wp-bars">
        <ChanceBar label="Our model" sub="results & form" kind="model" game={game} p={game.pHomeModel} />
        <ChanceBar label="Market" sub="betting odds" kind="market" game={game} p={game.pHomeMarket} />
      </div>
      <div className="mh-wp-read">
        <Comparison game={game} threshold={threshold} />
        {done && <Outcome game={game} />}
      </div>
    </li>
  );
}

export function WpBoard({ games, threshold, notice }: { games: WpGame[]; threshold: number; notice: string }) {
  return (
    <>
      <p className="mh-wp-intro">
        Each bar splits one game between the two teams: the longer, brighter side has the better chance to win. The top bar is
        our model, the bottom bar is the betting market, with the bookmaker&apos;s cut removed so both sides add up to 100%.
      </p>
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
