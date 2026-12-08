import type { ReactNode } from "react";
import type { GenericDetail, ModelDetail, ModelHubClient, ModelKey } from "../../services/modelHub";
import { EpPanels } from "./ep";
import { FgPanels } from "./fg";
import { FourthPanels } from "./fourth";
import { IngamePanels } from "./ingame";
import { RatingsPanels } from "./ratings";
import { WpPanels } from "./wp";

/**
 * The only place that knows the site's models by key. Everything here is optional: a model that is in
 * `index.json` but not in this registry gets a normal card and a generic page (champion, backtest,
 * prospective grading, limitations) with no model-specific panels.
 */
export interface ModelEntry {
  /** Short name for the compact "Frozen" line of the overview; defaults to the lower-cased model name. */
  shortLabel?: string;
  /** Model-specific panels shown between the page header and the backtest. */
  Panels: (props: { d: GenericDetail; client: ModelHubClient }) => ReactNode;
}

function entry<K extends ModelKey>(
  render: (d: Extract<ModelDetail, { key: K }>, client: ModelHubClient) => ReactNode,
  shortLabel?: string,
): ModelEntry {
  // The client only returns a file whose `key` matches the requested one, so the cast is the registry's contract.
  return { shortLabel, Panels: ({ d, client }) => render(d as Extract<ModelDetail, { key: K }>, client) };
}

export const MODEL_REGISTRY: Record<string, ModelEntry> = {
  wp_pregame: entry<"wp_pregame">((d, client) => <WpPanels d={d} client={client} />),
  ratings: entry<"ratings">((d) => <RatingsPanels d={d} />),
  ep: entry<"ep">((d) => <EpPanels d={d} />),
  fg: entry<"fg">((d) => <FgPanels d={d} />, "FG"),
  fourth: entry<"fourth">((d) => <FourthPanels d={d} />, "4th down"),
  wp_ingame: entry<"wp_ingame">((d) => <IngamePanels d={d} />),
};

export function modelEntry(key: string): ModelEntry | undefined {
  return Object.prototype.hasOwnProperty.call(MODEL_REGISTRY, key) ? MODEL_REGISTRY[key] : undefined;
}
