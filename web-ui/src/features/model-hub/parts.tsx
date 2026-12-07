import type { ReactNode } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import TeamMark from "../../components/TeamMark";
import {
  intervalVerdict,
  num,
  signed,
  type Backtest,
  type Champion,
  type CalibrationPoint,
  type Interval,
  type WeeklyRow,
} from "../../services/modelHub";

const SERIES_COLORS: Record<string, string> = {
  model: "var(--accent)",
  market: "#f4f5f7",
  nflverse: "#f4f5f7",
  coin: "#6b7280",
  zero: "#6b7280",
  actual: "#ff9f43",
  distance: "#9aa0a8",
  league: "#6b7280",
  table: "#9aa0a8",
  formulaPrior: "#9aa0a8",
  vegas: "#ff9f43",
  band1: "#7aa2ff",
  band2: "#d7ff3f",
  band3: "#ff9f43",
  band4: "#ff4d4d",
};

export function Section({ id, kicker, title, children, aside }: {
  id?: string; kicker?: string; title: string; children: ReactNode; aside?: ReactNode;
}) {
  return (
    <section className="mh-section" id={id} aria-labelledby={id ? `${id}-title` : undefined}>
      <header className="mh-section-head">
        <div>
          {kicker && <p className="mh-kicker">{kicker}</p>}
          <h2 className="mh-section-title" id={id ? `${id}-title` : undefined}>{title}</h2>
        </div>
        {aside && <div className="mh-section-aside">{aside}</div>}
      </header>
      {children}
    </section>
  );
}

export function TeamTag({ team, strong = false }: { team: string; strong?: boolean }) {
  return (
    <span className={`mh-team ${strong ? "strong" : ""}`}>
      <TeamMark abbr={team} className="mh-team-logo" />
      {team}
    </span>
  );
}

export function ChampionChip({ champion }: { champion: Champion }) {
  return (
    <dl className="mh-champion">
      <div><dt>Champion</dt><dd>v{champion.version}</dd></div>
      <div><dt>Algorithm</dt><dd>{champion.algorithm}</dd></div>
      {champion.paramsSha256 && <div><dt>Params</dt><dd>{champion.paramsSha256}</dd></div>}
    </dl>
  );
}

const VERDICT_TEXT = {
  better: "Model ahead, and the interval excludes zero",
  worse: "Reference ahead, and the interval excludes zero",
  unclear: "Too early to call: the interval crosses zero",
};

/** Forest-plot style: model minus reference with its 95% bootstrap interval. Negative = model better. */
export function IntervalPlot({ ci, label, unit, digits = 3 }: {
  ci: Interval | null | undefined; label: string; unit: string; digits?: number;
}) {
  const verdict = intervalVerdict(ci);
  if (!ci || ci.diff === null || ci.lo === null || ci.hi === null || verdict === null) {
    return <p className="mh-muted">No comparable games yet for {label}.</p>;
  }
  const span = Math.max(Math.abs(ci.lo), Math.abs(ci.hi), Math.abs(ci.diff), 1e-9) * 1.15;
  const x = (v: number) => 50 + (v / span) * 46;
  return (
    <figure className={`mh-interval ${verdict}`}>
      <figcaption>
        <span className="mh-interval-label">vs {label}</span>
        <span className="mh-interval-value">
          {signed(ci.diff, digits)} <span className="mh-unit">{unit}</span>
        </span>
      </figcaption>
      <svg viewBox="0 0 100 18" preserveAspectRatio="none" role="img"
        aria-label={`Difference ${signed(ci.diff, digits)}, 95% interval ${signed(ci.lo, digits)} to ${signed(ci.hi, digits)}`}>
        <line x1="50" x2="50" y1="1" y2="17" className="mh-interval-zero" />
        <line x1={x(ci.lo)} x2={x(ci.hi)} y1="9" y2="9" className="mh-interval-bar" />
        <line x1={x(ci.lo)} x2={x(ci.lo)} y1="5.5" y2="12.5" className="mh-interval-bar" />
        <line x1={x(ci.hi)} x2={x(ci.hi)} y1="5.5" y2="12.5" className="mh-interval-bar" />
        <line x1={x(ci.diff)} x2={x(ci.diff)} y1="9" y2="9" className="mh-interval-dot" />
      </svg>
      <div className="mh-interval-axis" aria-hidden="true">
        <span>← model better</span><span>0</span><span>reference better →</span>
      </div>
      <p className="mh-interval-read">
        {VERDICT_TEXT[verdict]} · 95% interval {signed(ci.lo, digits)} to {signed(ci.hi, digits)} · {ci.clusters} games
        resampled
      </p>
    </figure>
  );
}

const ROLE_LABEL = { candidate: "Candidate", reference: "Reference", baseline: "Baseline" } as const;
const METRIC_LABEL: Record<string, string> = {
  log_loss: "Log loss", brier: "Brier", ece: "ECE", accuracy: "Accuracy", auc: "AUC", rmse: "RMSE", mae: "MAE",
  winner_acc: "Winner acc.", ep_mae: "EP MAE", ep_bias: "EP bias",
};

export function BacktestTable({ backtest }: { backtest: Backtest }) {
  const lower = new Set(["log_loss", "brier", "ece", "rmse", "mae", "ep_mae"]);
  return (
    <div className="mh-table-wrap">
      <table className="mh-table">
        <caption className="sr-only">Walk-forward backtest, pooled over all test splits</caption>
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col">Role</th>
            <th scope="col" className="num">n</th>
            {backtest.metrics.map((m) => (
              <th scope="col" className="num" key={m}>{METRIC_LABEL[m] ?? m}{lower.has(m) ? " ↓" : ""}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {backtest.rows.map((r) => (
            <tr key={r.model} className={r.selected ? "selected" : r.role}>
              <th scope="row">
                <span className="mh-model-name">{r.model}</span>
                {r.label && <span className="mh-model-label">{r.label}</span>}
              </th>
              <td>
                <span className={`mh-role ${r.role}`}>{r.selected ? "Champion" : ROLE_LABEL[r.role]}</span>
              </td>
              <td className="num">{r.n.toLocaleString("en-US")}</td>
              {backtest.metrics.map((m) => (
                <td className="num" key={m}>{num(r.metrics[m], m === "ep_bias" ? 3 : 4)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const tooltipStyle = {
  background: "#181b1f",
  border: "1px solid #2b3037",
  borderRadius: 4,
  fontFamily: "IBM Plex Mono, monospace",
  fontSize: 11,
  color: "#f4f5f7",
};
const axisTick = { fill: "#9aa0a8", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" };

export function ChartFrame({ label, children, height = 260 }: { label: string; children: ReactNode; height?: number }) {
  return (
    <div className="mh-chart" role="img" aria-label={label} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">{children as never}</ResponsiveContainer>
    </div>
  );
}

export function SeriesChart({ rows, x, series, label, xFormat, yDomain, yDigits = 3 }: {
  rows: Record<string, number | null>[];
  x: string;
  series: { key: string; name: string }[];
  label: string;
  xFormat?: (v: number) => string;
  yDomain?: [number | "auto", number | "auto"];
  yDigits?: number;
}) {
  return (
    <ChartFrame label={label}>
      <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid stroke="#21262d" vertical={false} />
        <XAxis dataKey={x} tick={axisTick} tickLine={false} axisLine={{ stroke: "#2b3037" }}
          tickFormatter={xFormat} type="number" domain={["dataMin", "dataMax"]} allowDecimals={false} />
        <YAxis tick={axisTick} tickLine={false} axisLine={false} width={48} domain={yDomain ?? ["auto", "auto"]}
          tickFormatter={(v: number) => v.toFixed(yDigits >= 2 ? 2 : yDigits)} />
        <Tooltip contentStyle={tooltipStyle} labelFormatter={(v) => (xFormat ? xFormat(Number(v)) : String(v))}
          formatter={(v) => (typeof v === "number" ? v.toFixed(yDigits) : String(v))} />
        <Legend wrapperStyle={{ fontFamily: "IBM Plex Mono, monospace", fontSize: 11, color: "#9aa0a8" }} />
        {series.map((s) => (
          <Line key={s.key} dataKey={s.key} name={s.name} stroke={SERIES_COLORS[s.key] ?? "#9aa0a8"}
            strokeWidth={s.key === "model" ? 2.4 : 1.5} strokeDasharray={s.key === "coin" || s.key === "zero" || s.key === "league" ? "4 4" : s.key === "nflverse" ? "6 4" : undefined}
            dot={{ r: s.key === "model" ? 3 : 2 }} isAnimationActive={false} connectNulls />
        ))}
      </LineChart>
    </ChartFrame>
  );
}

export function CalibrationChart({ curves, names, label, domain, digits = 2 }: {
  curves: Record<string, CalibrationPoint[]>;
  names: Record<string, string>;
  label: string;
  domain: [number, number];
  digits?: number;
}) {
  return (
    <ChartFrame label={label} height={300}>
      <LineChart margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
        <CartesianGrid stroke="#21262d" />
        <XAxis type="number" dataKey="pred" domain={domain} tick={axisTick} tickLine={false}
          axisLine={{ stroke: "#2b3037" }} tickFormatter={(v: number) => v.toFixed(digits === 0 ? 0 : 1)}
          label={{ value: "Predicted", position: "insideBottom", offset: -10, fill: "#6b7280", fontSize: 11 }} />
        <YAxis type="number" dataKey="actual" domain={domain} tick={axisTick} tickLine={false} axisLine={false}
          width={48} tickFormatter={(v: number) => v.toFixed(digits === 0 ? 0 : 1)} />
        <ReferenceLine segment={[{ x: domain[0], y: domain[0] }, { x: domain[1], y: domain[1] }]}
          stroke="#6b7280" strokeDasharray="4 4" ifOverflow="extendDomain" />
        <Tooltip contentStyle={tooltipStyle} formatter={(v) => (typeof v === "number" ? v.toFixed(3) : String(v))}
          labelFormatter={() => ""} />
        <Legend wrapperStyle={{ fontFamily: "IBM Plex Mono, monospace", fontSize: 11, color: "#9aa0a8", paddingTop: 12 }} />
        {Object.entries(curves).map(([key, pts]) => (
          <Line key={key} data={pts} dataKey="actual" name={names[key] ?? key} stroke={SERIES_COLORS[key] ?? "#9aa0a8"}
            strokeWidth={key === "model" ? 2.4 : 1.5} dot={{ r: key === "model" ? 3 : 2 }} isAnimationActive={false} />
        ))}
      </LineChart>
    </ChartFrame>
  );
}

export function WeeklyTable({ rows, series, digits = 3 }: {
  rows: WeeklyRow[]; series: { key: string; name: string }[]; digits?: number;
}) {
  return (
    <div className="mh-table-wrap">
      <table className="mh-table compact">
        <thead>
          <tr>
            <th scope="col">Week</th>
            <th scope="col" className="num">n</th>
            {series.map((s) => <th scope="col" className="num" key={s.key}>{s.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.season}-${r.week}`}>
              <th scope="row">{r.season} · W{String(r.week).padStart(2, "0")}</th>
              <td className="num">{r.n.toLocaleString("en-US")}</td>
              {series.map((s) => (
                <td className={`num ${s.key === "model" ? "hl" : ""}`} key={s.key}>{num(r[s.key] as number | null, digits)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Limitations({ items }: { items: string[] }) {
  return (
    <ul className="mh-limits">
      {items.map((t) => <li key={t}>{t}</li>)}
    </ul>
  );
}
