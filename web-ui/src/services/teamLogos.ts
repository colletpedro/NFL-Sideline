/**
 * Team logos, hotlinked from ESPN's public CDN (owner decision, 2026-12-02; see NOTICE.md).
 * Images are not stored in the repository. Every renderer falls back to a local mark if
 * the image fails to load.
 */
const ESPN_PATH: Record<string, string> = {
  ARI: "500/ari", ATL: "500/atl", BAL: "500/bal", BUF: "500/buf", CAR: "500-dark/car", CHI: "500/chi",
  CIN: "500/cin", CLE: "500/cle", DAL: "500/dal", DEN: "500/den", DET: "500/det", GB: "500/gb",
  HOU: "500/hou", IND: "500/ind", JAX: "500/jax", KC: "500/kc", LA: "500/lar", LAR: "500/lar",
  LAC: "500/lac", LV: "500/lv", MIA: "500/mia", MIN: "500/min", NE: "500/ne", NO: "500/no",
  NYG: "500/nyg", NYJ: "500/nyj", PHI: "500/phi", PIT: "500/pit", SEA: "500/sea", SF: "500/sf",
  TB: "500/tb", TEN: "500/ten", WAS: "500/wsh", WSH: "500/wsh",
};

export function espnLogo(abbr: string | null | undefined): string | null {
  const path = abbr ? ESPN_PATH[abbr.toUpperCase()] : undefined;
  return path ? `https://a.espncdn.com/i/teamlogos/nfl/${path}.png` : null;
}
