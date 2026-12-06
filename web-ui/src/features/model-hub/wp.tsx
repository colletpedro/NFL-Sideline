import { useEffect, useState } from "react";
import {
  gameDate, kickoffLabel, modelSideWon, shortDate,
  type ModelDetail, type ModelHubClient, type RatingsGame, type WpDetail, type WpGame,
} from "../../services/modelHub";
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

/** Ratings-model margins (home +) and market spreads, by game id. The WP model itself has no spread. */
export type SpreadIndex = ReadonlyMap<string, RatingsGame>;

export function spreadIndex(d: ModelDetail | null | undefined): SpreadIndex {
  if (!d || d.key !== "ratings") return new Map();
  return new Map([...d.prospective.games, ...(d.upcoming?.games ?? [])].map((g) => [g.gameId, g]));
}

function by(margin: number, game: WpGame): string {
  const m = Math.round(margin * 10) / 10;
  if (m === 0) return "even";
  return `${m > 0 ? game.home : game.away} by ${Math.abs(m).toFixed(1)}`;
}

/** Model minus market, in two units. A difference, never an edge or a bet. */
function Gaps({ game, threshold, spread }: { game: WpGame; threshold: number; spread?: RatingsGame }) {
  let chance = "No market";
  if (game.pHomeModel !== null && game.pHomeMarket !== null) {
    const diff = split(game.pHomeModel).home - split(game.pHomeMarket).home;
    chance = diff === 0 ? "Same" : `+${Math.abs(diff)} pp ${diff > 0 ? game.home : game.away}`;
  }
  const hasSpread = spread && spread.predMargin !== null && spread.spread !== null;
  let pts = "";
  if (hasSpread) {
    const diff = Math.round((spread.predMargin! - spread.spread!) * 10) / 10;
    pts = diff === 0 ? "Same" : `+${Math.abs(diff).toFixed(1)} pts ${diff > 0 ? game.home : game.away}`;
  }
  const big = game.modelMinusMarketPp !== null && Math.abs(game.modelMinusMarketPp) > threshold;
  return (
    <div className="mh-gaps">
      <p className="mh-gaps-title">
        Model vs market
        {big && <span className="mh-gap-flag" title="Gaps this big usually mean the market knows something the model can't see, such as injuries or lineup news.">Big gap</span>}
      </p>
      <dl>
        <div><dt>Win chance</dt><dd>{chance}</dd></div>
        {hasSpread && (
          <div>
            <dt>Spread<small>ratings model</small></dt>
            <dd>{pts}<small>model {by(spread.predMargin!, game)} · market {by(spread.spread!, game)}</small></dd>
          </div>
        )}
      </dl>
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

export function WpGameRow({ game, threshold, spreads }: { game: WpGame; threshold: number; spreads?: SpreadIndex }) {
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
        <Gaps game={game} threshold={threshold} spread={spreads?.get(game.gameId)} />
        {done && <Outcome game={game} />}
      </div>
    </li>
  );
}

export function WpBoard({ games, threshold, notice, spreads }: {
  games: WpGame[]; threshold: number; notice: string; spreads?: SpreadIndex;
}) {
  return (
    <>
      <p className="mh-wp-intro">
        Each bar splits one game between the two teams: the longer, brighter side has the better chance to win. Top bar: our
        model. Bottom bar: the betting market, with the bookmaker&apos;s cut removed. On the right, how far apart they are, in
        percentage points (pp) of win chance and in points of spread (from our ratings model). A big gap usually means the
        market knows something the model can&apos;t see, such as injuries or lineup news.
      </p>
      <ul className="mh-wp-list">
        {games.map((g) => <WpGameRow key={g.gameId} game={g} threshold={threshold} spreads={spreads} />)}
      </ul>
      <p className="mh-notice" role="note">{notice}</p>
    </>
  );
}

export function WpPanels({ d, client }: { d: WpDetail; client: ModelHubClient }) {
  const p = d.prospective;
  const [spreads, setSpreads] = useState<SpreadIndex | undefined>(undefined);
  useEffect(() => {
    let live = true;
    client.getModel("ratings").then((r) => live && setSpreads(spreadIndex(r)), () => undefined);
    return () => { live = false; };
  }, [client]);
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
          <WpBoard games={d.upcoming.games} threshold={d.largeGapThresholdPp} notice={d.marketNotice} spreads={spreads} />
          <p className="mh-note">For upcoming games the market is the latest moneyline at publication, not the closing line.</p>
        </Section>
      )}

      <Section id="graded-games" kicker="Every prospective game" title="What happened">
        <WpBoard games={[...p.games].reverse()} threshold={d.largeGapThresholdPp} notice={d.marketNotice} spreads={spreads} />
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
