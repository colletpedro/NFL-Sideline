/**
 * Model hub data (ADR-013). Static JSON under /data/models in every mode: the hub is
 * published by `research/model_hub/cli.py publish`, never served by the Spring API.
 * Contract: docs/model-hub-contract.md (`contract: "model-hub"`, `schemaVersion: 1`).
 */

export const HUB_CONTRACT = "model-hub";
export const HUB_SCHEMA_VERSION = 1;
/** Keys with dedicated typed detail panels. The site accepts any other key present in `index.json` generically. */
export const MODEL_KEYS = ["wp_pregame", "ratings", "ep", "fg", "fourth", "wp_ingame"] as const;
export type ModelKey = (typeof MODEL_KEYS)[number];

export interface DataThrough {
  season: number;
  week: number;
  lastGameUtc: string;
}

export interface Champion {
  version: number;
  algorithm: string;
  paramsSha256: string | null;
  codeSha256: string | null;
}

export interface Headline {
  metric: string;
  label: string;
  value: number | null;
  reference: { label: string; value: number | null };
  n: number;
  unit: string;
  lowerIsBetter: boolean;
}

export interface HubIndex {
  contract: string;
  schemaVersion: number;
  generatedAt: string;
  dataThrough: DataThrough;
  buildSha256: string;
  prospective: { cutoffUtc: string; rule: string };
  /** Seasons with a `fourth_games/<season>.json` file. Optional: older files lack it. */
  fourthGamesSeasons?: number[];
  models: HubIndexModel[];
}

export interface HubIndexModel {
  key: string;
  name: string;
  question: string;
  champion: Champion;
  cutoffUtc?: string;
  headline: Headline;
  /** Paired interval of the headline (model minus its reference). Optional: older files lack it. */
  pairedInterval?: Interval | null;
  /** Metric unit shown next to the interval, e.g. "log loss" or "pts RMSE". */
  metricUnit?: string;
  /** Decimal places for the headline and the interval. */
  digits?: number;
  /** Week whose first kickoff came after the freeze. */
  frozenBeforeWeek?: number | null;
}

export interface Interval {
  diff: number | null;
  lo: number | null;
  hi: number | null;
  resamples: number;
  clusters: number;
}

export interface WeeklyRow {
  season: number;
  week: number;
  n: number;
  [series: string]: number | null;
}

export interface BacktestRow {
  model: string;
  label: string | null;
  role: "candidate" | "baseline" | "reference";
  selected: boolean;
  n: number;
  metrics: Record<string, number | null>;
}

export interface CalibrationPoint {
  pred: number | null;
  actual: number | null;
  n: number;
}

export interface Backtest {
  testSeasons: [number, number];
  splits: number;
  selectionRule: string;
  selected: string;
  beatsBaselines: boolean;
  dataSha256: string | null;
  metrics: string[];
  rows: BacktestRow[];
  bySeason?: ({ season: number } & Record<string, number | null>)[];
  calibration?: Record<string, CalibrationPoint[]>;
  reference?: { label: string; n: number; logLoss: number | null; brier: number | null; modelLogLoss: number | null; note: string };
}

export interface Prospective {
  cutoffUtc: string;
  unit: string;
  n: number;
  nWithMarket?: number;
  games?: number;
  metrics: Record<string, number | null>;
  references: Record<string, Record<string, number | null>>;
  weekly: WeeklyRow[];
  note: string;
  vsMarket?: Interval | null;
  vsCoin?: Interval | null;
  vsZero?: Interval | null;
  vsNflverse?: Interval | null;
  vsTable?: Interval | null;
  vsVegas?: Interval | null;
  vsFormulaPrior?: Interval | null;
}

interface GameBase {
  gameId: string;
  season: number;
  week: number;
  kickoffUtc: string | null;
  home: string;
  away: string;
  neutral: boolean;
  homeScore: number | null;
  awayScore: number | null;
}

export interface WpGame extends GameBase {
  homeWon: boolean | null;
  pHomeModel: number | null;
  pHomeMarket: number | null;
  modelMinusMarketPp: number | null;
  largeGap: boolean;
}

export interface RatingsGame extends GameBase {
  predMargin: number | null;
  spread: number | null;
  actualMargin: number | null;
}

export interface DetailBase {
  contract: string;
  schemaVersion: number;
  generatedAt: string;
  dataThrough: DataThrough;
  buildSha256: string;
  name: string;
  question: string;
  summary: string;
  target: string;
  champion: Champion;
  backtest: Backtest;
  limitations: string[];
}

export interface WpDetail extends DetailBase {
  key: "wp_pregame";
  prospective: Prospective & { games: WpGame[] };
  upcoming: { season: number; week: number; games: WpGame[] } | null;
  marketNotice: string;
  largeGapThresholdPp: number;
}

export interface RatingsDetail extends DetailBase {
  key: "ratings";
  prospective: Prospective & { games: RatingsGame[] };
  upcoming: { season: number; week: number; games: RatingsGame[] } | null;
  ranking: {
    season: number;
    asOfUtc: string | null;
    note: string;
    teams: { rank: number; team: string; rating: number; ratingAtFreeze: number | null; wins: number; losses: number; ties: number }[];
  };
}

export interface EpDetail extends DetailBase {
  key: "ep";
  prospective: Prospective;
  curve: { season: number; situation: string; points: { yardsToGoal: number; model: number; nflverse: number; n: number }[] };
}

export type KickerSignal = "above" | "below" | "inconclusive" | "few_kicks";

export interface KickerLine {
  attempts: number;
  made: number;
  expected: number;
  fgoe: number;
  fgoeLow90: number;
  fgoeHigh90: number;
  signal: KickerSignal;
}

export interface KickerSeason extends KickerLine {
  kickerId: string;
  kicker: string;
  teams: string[];
}

export interface TeamKicker {
  kickerId: string;
  kicker: string;
  byWeek: (KickerLine & { throughWeek: number })[];
}

export interface FgKickers {
  season: number;
  throughWeek: number;
  minSignalAttempts: number;
  interval: string;
  rows: KickerSeason[];
  byTeam: Record<string, TeamKicker[]>;
}

export interface FgDetail extends DetailBase {
  key: "fg";
  prospective: Prospective;
  curve: { seasons: [number, number]; points: { from: number; to: number; n: number; actual: number; model: number; nflverse: number }[] };
  kickers: FgKickers;
}

export type FourthAction = "go" | "fg" | "punt";

export interface FourthValues {
  go: number | null;
  fg: number | null;
  punt: number | null;
  pConvert: number | null;
}

export interface FourthCell extends FourthValues {
  yardsToGoal: number;
  toGo: number;
  recommended: FourthAction;
  margin: number | null;
}

export interface FourthCall extends FourthValues {
  gameId: string;
  week: number;
  team: string;
  opponent: string;
  quarter: number;
  toGo: number;
  yardsToGoal: number;
  chosen: FourthAction;
  recommended: FourthAction;
  pointsLeft: number | null;
}

export interface FourthDetail extends DetailBase {
  key: "fourth";
  prospective: Prospective;
  reality: {
    seasons: [number, number];
    unit: string;
    rows: { action: FourthAction | "all"; label: string; n: number; predicted: number; realized: number; bias: number; lo: number; hi: number }[];
    goByPredicted: { predicted: number; realized: number; n: number }[];
  };
  trend: { season: number; n: number; agree: number; goClear: number; wentForIt: number | null; leftPerPlay: number }[];
  map: { season: number; closeMargin: number; state: string; cells: FourthCell[] };
  teams: {
    season: number;
    throughWeek: number;
    rows: { team: string; fourthDowns: number; wentForIt: number; clearMisses: number; pointsLeft: number; perGame: number }[];
  };
  calls: { season: number; rows: FourthCall[] };
  sensitivity: { changedShare: number; note: string };
}

/** One fourth down in `fourth_games/<season>.json` (docs/model-hub-contract.md). `clock` = seconds left in the GAME. */
export interface FourthPlay {
  quarter: number;
  clock: number;
  team: string;
  toGo: number;
  yardsToGoal: number;
  chosen: FourthAction;
  recommended: FourthAction;
  go: number | null;
  fg: number | null;
  punt: number | null;
  pConvert: number | null;
  pointsLeft: number | null;
  close: boolean;
  late: boolean;
  converted: boolean | null;
}

/** Not a model: the fourth downs of every played game of one season, keyed by the nflverse game id. */
export interface FourthGames {
  contract: string;
  schemaVersion: number;
  generatedAt: string;
  dataThrough: DataThrough;
  buildSha256: string;
  season: number;
  throughWeek: number;
  games: Record<string, FourthPlay[]>;
}

/** Paired comparison of the in-game model against one reference: model minus reference, negative = model better. */
export interface IngameComparison {
  reference: string;
  label: string;
  role: "baseline" | "reference";
  logLoss: Interval;
  brier: Interval;
}

export type IngameSeries = "model" | "formulaPrior" | "nflverse" | "vegas" | "marketPrior";

export interface IngameBand {
  band: string;
  label: string;
  fromExclusive: number;
  toInclusive: number;
  n: number;
  logLoss: Record<IngameSeries, number | null>;
  ece: Partial<Record<IngameSeries, number | null>>;
  vs: Record<Exclude<IngameSeries, "model">, Interval>;
}

export interface IngameCalibrationBand {
  band: string;
  label: string;
  points: CalibrationPoint[];
}

export interface IngameAlert {
  band: string;
  label: string;
  decile: number;
  n: number;
  pred: number;
  actual: number;
  diff: number;
}

/** One play of the example game; every probability is the HOME team's chance to win. `clock` = seconds left in the game. */
export interface IngamePoint {
  clock: number;
  model: number | null;
  nflverse: number | null;
  vegas: number | null;
  homeLead: number;
}

export interface IngameExample {
  gameId: string;
  season: number;
  week: number;
  kickoffUtc: string | null;
  home: string;
  away: string;
  homeScore: number;
  awayScore: number;
  selection: string;
  points: IngamePoint[];
}

export interface WpIngameDetail extends DetailBase {
  key: "wp_ingame";
  backtest: Backtest & {
    comparisons: { model: string; unit: string; games: number; rows: IngameComparison[]; note: string };
  };
  bands: { unit: string; rows: IngameBand[] };
  calibrationByBand: { alertRule: string; decilesChecked: number; bands: IngameCalibrationBand[]; alerts: IngameAlert[] };
  example: IngameExample | null;
  prospective: Prospective;
}

/** What every model file has; enough to render a model the site has no dedicated panels for. */
export interface GenericDetail extends DetailBase {
  key: string;
  prospective: Prospective;
}

export type ModelDetail = WpDetail | RatingsDetail | EpDetail | FgDetail | FourthDetail | WpIngameDetail;

export class ModelHubError extends Error {}

export function isModelKey(value: string | undefined): value is ModelKey {
  return value !== undefined && (MODEL_KEYS as readonly string[]).includes(value);
}

const NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];

/** Count in words up to twelve, digits beyond. */
export function countWord(n: number): string {
  return Number.isInteger(n) && n >= 0 && n < NUMBER_WORDS.length ? NUMBER_WORDS[n] : String(n);
}

function checkContract<T extends { contract?: unknown; schemaVersion?: unknown }>(data: T, file: string): T {
  if (data?.contract !== HUB_CONTRACT || data?.schemaVersion !== HUB_SCHEMA_VERSION) {
    throw new ModelHubError(`Unsupported model hub file: ${file}`);
  }
  return data;
}

export class ModelHubClient {
  private readonly cache = new Map<string, Promise<unknown>>();

  constructor(private readonly fetchImpl: typeof fetch = (...args) => fetch(...args)) {}

  getIndex(): Promise<HubIndex> {
    return this.load<HubIndex>("index.json");
  }

  /**
   * Detail file of one model. Typed as the closed union because the specific panels narrow on `key`; for a key
   * the site does not know, the file is whatever the contract guarantees (`GenericDetail`) and is only read generically.
   */
  getModel(key: string): Promise<ModelDetail> {
    return this.load<ModelDetail>(`${key}.json`).then((d) => {
      if (d.key !== key) throw new ModelHubError(`Unexpected model in ${key}.json`);
      return d;
    });
  }

  /**
   * Fourth downs of one season (`fourth_games/<season>.json`), or null when the index does not list that season,
   * so a game of another year never costs a request that would 404.
   */
  async getFourthGames(season: number): Promise<FourthGames | null> {
    const index = await this.getIndex();
    if (!index.fourthGamesSeasons?.includes(season)) return null;
    return this.load<FourthGames>(`fourth_games/${season}.json`);
  }

  clearCache(): void {
    this.cache.clear();
  }

  private load<T>(file: string): Promise<T> {
    let pending = this.cache.get(file) as Promise<T> | undefined;
    if (!pending) {
      pending = this.fetchImpl(`/data/models/${file}`, { method: "GET", headers: { Accept: "application/json" } })
        .then(async (response) => {
          if (!response.ok) throw new ModelHubError(`Could not load ${file} (${response.status})`);
          return checkContract((await response.json()) as T & { contract?: unknown; schemaVersion?: unknown }, file);
        });
      pending.catch(() => this.cache.delete(file));
      this.cache.set(file, pending);
    }
    return pending;
  }
}

export const modelHub = new ModelHubClient();

/** nflverse uses LA for the Rams; the site's color table uses LAR. */
export function colorKey(team: string): string {
  return team === "LA" ? "LAR" : team;
}

export function pct(p: number | null | undefined, digits = 0): string {
  return p === null || p === undefined ? "—" : `${(p * 100).toFixed(digits)}%`;
}

export function num(v: number | null | undefined, digits = 3): string {
  return v === null || v === undefined ? "—" : v.toFixed(digits);
}

export function signed(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return "—";
  const s = v.toFixed(digits);
  return v > 0 ? `+${s}` : s.replace("-", "−");
}

export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}

/** Game day as fans see it (US Eastern), so Monday night stays Monday. */
export function gameDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" });
}

/** Which side the model leaned to, or null when the displayed probability is a coin flip. */
export function modelSideWon(p: number | null, homeWon: boolean | null): boolean | null {
  if (p === null || homeWon === null || Math.abs(p - 0.5) < 0.005) return null;
  return p > 0.5 === homeWon;
}

export function kickoffLabel(iso: string | null | undefined): string {
  if (!iso) return "TBD";
  const d = new Date(iso);
  const day = d.toLocaleDateString("en-US", { weekday: "short", timeZone: "America/New_York" });
  const time = d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
  return `${day} ${time} ET`;
}

/** Plain-language reading of a bootstrap interval for a lower-is-better loss. */
export function intervalVerdict(ci: Interval | null | undefined): "better" | "worse" | "unclear" | null {
  if (!ci || ci.lo === null || ci.hi === null) return null;
  if (ci.hi < 0) return "better";
  if (ci.lo > 0) return "worse";
  return "unclear";
}

/**
 * A team's kickers as they stood before a given week of the published season: for each kicker, the last
 * cumulative line with throughWeek < week. Returns [] for another season or when nobody had kicked yet,
 * so a game page never shows kicks that happened after its own week. Accepts LAR or LA for the Rams.
 */
export function kickersBeforeWeek(k: FgKickers, team: string, season: number, week: number): (KickerLine & { kickerId: string; kicker: string; throughWeek: number })[] {
  if (season !== k.season) return [];
  const out = [];
  for (const kk of k.byTeam[team === "LAR" ? "LA" : team] ?? []) {
    const before = kk.byWeek.filter((w) => w.throughWeek < week);
    if (before.length) out.push({ kickerId: kk.kickerId, kicker: kk.kicker, ...before[before.length - 1] });
  }
  return out.sort((a, b) => b.attempts - a.attempts || a.kicker.localeCompare(b.kicker));
}

export const ACTION_LABEL: Record<FourthAction, string> = { go: "Go for it", fg: "Field goal", punt: "Punt" };

/** Field position from the offense's side: yards to the opponent's goal line → "Own 25", "Midfield", "Opp 30". */
export function fieldSpot(yardsToGoal: number): string {
  if (yardsToGoal === 50) return "Midfield";
  return yardsToGoal > 50 ? `Own ${100 - yardsToGoal}` : `Opp ${yardsToGoal}`;
}

export const SIGNAL_LABEL: Record<KickerSignal, string> = {
  above: "Above expected",
  below: "Below expected",
  inconclusive: "Can't tell yet",
  few_kicks: "Too few kicks",
};

/** Quarter label and the clock inside the quarter: "Q2 4:12", "OT 7:30". */
export function playClock(quarter: number, gameSecondsRemaining: number): string {
  const left = quarter >= 5 ? gameSecondsRemaining : gameSecondsRemaining - (4 - quarter) * 900;
  const secs = Math.max(0, Math.round(left));
  return `${quarter >= 5 ? "OT" : `Q${quarter}`} ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
}

export interface FourthTotals {
  fourthDowns: number;
  wentForIt: number;
  pointsLeft: number;
  lateGame: number;
}

/** Totals leave out the end of the game (last 10 minutes of the 4th quarter, overtime), as the model page does. */
export function fourthTotals(plays: FourthPlay[]): FourthTotals {
  const counted = plays.filter((p) => !p.late);
  return {
    fourthDowns: counted.length,
    wentForIt: counted.filter((p) => p.chosen === "go").length,
    pointsLeft: counted.reduce((sum, p) => sum + (p.pointsLeft ?? 0), 0),
    lateGame: plays.length - counted.length,
  };
}
