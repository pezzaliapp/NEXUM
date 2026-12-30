// A SECOND SOURCE (2026-12-30): is the event on screen also in the published table of a second source, which determines
// the same events by itself? Same event = close enough in time and place; the limits, the measures behind them and every
// word are configuration (config/secondsource.json). An event not found is never said to be false, and one outside what
// was downloaded is never said to be missing. Pure functions.

export interface Limits { maxSeconds: number; maxKm: number; settleHours: number }
export type Row = [t: number, lat: number, lon: number, depth: number | null, value: number | null, valueType: string | null, id: string];
/** What was asked of the second source: [from, to, smallest value, downloaded at] (ms). */
export type Window = [from: number, to: number, minValue: number, fetched: number];
export interface Observed { t: number; lat: number; lon: number; value: number | null }
export type Verdict =
  | { kind: "confirmed"; id: string; value: number | null; seconds: number; km: number }
  | { kind: "absent" } | { kind: "pending" } | { kind: "outside" };

export function distanceKm(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const r = Math.PI / 180;
  const h = Math.sin(((bLat - aLat) * r) / 2) ** 2 + Math.cos(aLat * r) * Math.cos(bLat * r) * Math.sin(((bLon - aLon) * r) / 2) ** 2;
  return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** rows are sorted by time (the connector's order). */
export function compare(o: Observed, rows: Row[], windows: Window[], lim: Limits): Verdict {
  const span = lim.maxSeconds * 1000;
  let lo = 0, hi = rows.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m][0] < o.t - span) lo = m + 1; else hi = m; }
  let best: Verdict | null = null, score = Infinity;
  for (let i = lo; i < rows.length && rows[i][0] <= o.t + span; i++) {
    const [t, lat, lon, , value, , id] = rows[i];
    const seconds = Math.abs(t - o.t) / 1000, km = distanceKm(o.lat, o.lon, lat, lon);
    const v = seconds / lim.maxSeconds + km / lim.maxKm;
    if (km <= lim.maxKm && v < score) { score = v; best = { kind: "confirmed", id, value, seconds, km }; }
  }
  if (best) return best;
  const w = windows.find(([a, b]) => o.t >= a && o.t < b);
  if (!w || o.value == null || o.value < w[2]) return { kind: "outside" };
  return { kind: o.t > w[3] - lim.settleHours * 3_600_000 ? "pending" : "absent" };
}
