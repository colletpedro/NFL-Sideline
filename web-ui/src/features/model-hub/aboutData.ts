import type { GenericDetail } from "../../services/modelHub";

export const REPO = "https://github.com/colletpedro/NFL-Sideline";

/** Figures counted in the repository (tests: pytest --collect-only; decisions: docs/plans/model-hub-v1/DECISIONS.md); they are not in the published JSON. */
export const CASE_STUDY_AS_OF = "Dec 8, 2026";
export const CASE_STUDY_FACTS = {
  testFunctions: 343,
  testModules: 20,
  decisions: 19,
  seasonsAcquired: 16,
  firstSeason: 2011,
};

export interface BacktestFigures {
  key: string;
  name: string;
  champion: string;
  metric: string;
  n: number;
  model: number | null;
  baseline: { name: string; value: number } | null;
  reference: { name: string; value: number } | null;
}

export const METRIC_LABEL: Record<string, string> = { log_loss: "log loss", rmse: "RMSE (pts)" };

/** Pooled walk-forward figures of the champion against its best baseline and best reference (lower is better). */
export function backtestFigures(d: GenericDetail): BacktestFigures | null {
  const metric = d.backtest.metrics[0];
  const sel = d.backtest.rows.find((r) => r.selected);
  const value = (r: { metrics: Record<string, number | null> }) => r.metrics[metric];
  if (!metric || !sel) return null;
  const best = (role: "baseline" | "reference") => {
    const rows = d.backtest.rows.filter((r) => r.role === role && value(r) !== null && value(r) !== undefined);
    if (rows.length === 0) return null;
    const r = rows.reduce((a, b) => ((value(b) as number) < (value(a) as number) ? b : a));
    return { name: r.label ?? r.model, value: value(r) as number };
  };
  return {
    key: d.key, name: d.name, champion: sel.model, metric, n: sel.n, model: value(sel) ?? null,
    baseline: best("baseline"), reference: best("reference"),
  };
}

