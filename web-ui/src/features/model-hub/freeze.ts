import { countWord, shortDate, type HubIndex, type HubIndexModel } from "../../services/modelHub";

/** Models frozen at the same point (same week, or same cutoff when the week is unknown). */
export interface FreezeGroup {
  week: number | null;
  cutoffUtc: string | null;
  models: HubIndexModel[];
}

/** Groups the index models by freeze, earliest freeze first. Models keep their index order inside a group. */
export function freezeGroups(models: HubIndexModel[], fallbackCutoff: string | null = null): FreezeGroup[] {
  const groups = new Map<string, FreezeGroup>();
  for (const m of models) {
    const cutoff = m.cutoffUtc ?? fallbackCutoff;
    const week = m.frozenBeforeWeek ?? null;
    const id = week !== null ? `w${week}` : `c${cutoff ?? ""}`;
    const g = groups.get(id);
    if (g) g.models.push(m);
    else groups.set(id, { week, cutoffUtc: cutoff, models: [m] });
  }
  return [...groups.values()].sort((a, b) => (a.cutoffUtc ?? "").localeCompare(b.cutoffUtc ?? ""));
}

function joinList(items: string[], last = "and"): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} ${last} ${items[items.length - 1]}`;
}

function whenLabel(g: FreezeGroup): string {
  return g.week !== null ? `before week ${g.week}` : `on ${shortDate(g.cutoffUtc)}`;
}

/** "Six models" for the page title; digits above twelve. */
export function modelsTitle(count: number): string {
  const word = countWord(count);
  return `${word.charAt(0).toUpperCase()}${word.slice(1)} ${count === 1 ? "model" : "models"}, frozen before kickoff and graded every week since.`;
}

/** The freezing story of the hero paragraph, generated from the index. */
export function freezeStory(index: HubIndex): string {
  const [first, ...later] = freezeGroups(index.models, index.prospective.cutoffUtc);
  if (!first) return "";
  const n = first.models.length;
  const date = shortDate(first.cutoffUtc ?? index.prospective.cutoffUtc);
  const opening = later.length === 0
    ? `On ${date} ${n === 1 ? "the champion was" : `all ${countWord(n)} champions were`} frozen.`
    : `On ${date} the first ${n === 1 ? "champion was" : `${countWord(n)} champions were`} frozen`;
  if (later.length === 0) return opening;
  const parts = later.map((g, i) => {
    const names = joinList(g.models.map((m) => m.name.toLowerCase()));
    const head = i === 0 ? `${names} joined later and ${g.models.length === 1 ? "was" : "were"} frozen` : names;
    return `${head} ${whenLabel(g)}`;
  });
  return `${opening}; ${joinList(parts)}.`;
}

/** Value of the "Frozen" cell: the first freeze, then the later ones in brackets. */
export function freezeSummary(index: HubIndex, label: (m: HubIndexModel) => string): string {
  const [first, ...later] = freezeGroups(index.models, index.prospective.cutoffUtc);
  if (!first) return shortDate(index.prospective.cutoffUtc);
  const head = `${shortDate(first.cutoffUtc ?? index.prospective.cutoffUtc)}, ${whenLabel(first)}`;
  if (later.length === 0) return head;
  const rest = later.map((g) => `${joinList(g.models.map(label))}: ${g.week !== null ? `week ${g.week}` : shortDate(g.cutoffUtc)}`);
  return `${head} (${rest.join("; ")})`;
}
