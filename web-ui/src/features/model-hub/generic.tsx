import { num, shortDate, type GenericDetail, type HubIndexModel, type Interval } from "../../services/modelHub";
import { IntervalPlot, Section } from "./parts";

/** "vsNflverse" -> "nflverse", "vsTable" -> "table". */
function referenceLabel(key: string): string {
  return key.slice(2).replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
}

/**
 * Prospective grading for a model the site has no dedicated panels for: the headline from the index and every
 * paired interval the file carries. Nothing here assumes more than the contract guarantees.
 */
export function GenericProspective({ d, entry }: { d: GenericDetail; entry: HubIndexModel | undefined }) {
  const p = d.prospective;
  const unit = entry?.metricUnit ?? "";
  const digits = entry?.digits ?? 3;
  const h = entry?.headline;
  const intervals = Object.entries(p).filter(
    (kv): kv is [string, Interval] => kv[0].startsWith("vs") && typeof kv[1] === "object" && kv[1] !== null && "diff" in kv[1],
  );
  const hasN = typeof p.n === "number";
  return (
    <Section id="since-freeze" kicker={`Since ${shortDate(p.cutoffUtc)}${hasN ? ` · ${p.n.toLocaleString("en-US")} ${p.unit ?? ""}` : ""}`}
      title="Graded on data it had never seen">
      {h && (
        <div className="mh-score">
          <div className="mh-score-main">
            <p className="mh-stat"><span className="mh-stat-num">{num(h.value, digits)}</span>
              <span className="mh-stat-label">{h.label} {h.lowerIsBetter ? "↓" : "↑"}</span></p>
            <p className="mh-stat ref"><span className="mh-stat-num">{num(h.reference.value, digits)}</span>
              <span className="mh-stat-label">{h.reference.label}</span></p>
          </div>
        </div>
      )}
      {intervals.length > 0
        ? intervals.map(([key, ci]) => (
          <IntervalPlot key={key} ci={ci} label={referenceLabel(key)} unit={unit} digits={digits} />
        ))
        : <p className="mh-muted">No comparable data after the freeze yet.</p>}
      {p.note && <p className="mh-note">{p.note}</p>}
    </Section>
  );
}
