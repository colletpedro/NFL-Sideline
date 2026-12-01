// Team marks generated locally: a colored disc with the team abbreviation. No third-party artwork.
export function monogram(id: string, fill: string, ink = '#FFFFFF'): string {
  const label = id.toUpperCase();
  const size = label.length >= 3 ? 150 : 190;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 500" width="500" height="500">`
    + `<circle cx="250" cy="250" r="240" fill="${fill}"/>`
    + `<circle cx="250" cy="250" r="216" fill="none" stroke="${ink}" stroke-width="10" opacity="0.85"/>`
    + `<text x="250" y="250" fill="${ink}" font-family="Arial, Helvetica, sans-serif" font-weight="700" font-size="${size}" `
    + `text-anchor="middle" dominant-baseline="central">${label}</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}
