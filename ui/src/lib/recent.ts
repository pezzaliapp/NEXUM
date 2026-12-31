// WHAT CHANGED LATELY (2026-12-31): the wording of GET /recent-changes. Pure functions: the numbers are the service's.

export interface RecentWindow {
  start_ms: number;
  new: { n: number; late: number; types: [string, number][]; items: any[] };
  updated: { n: number; items: any[] };
  withdrawn: { n: number; items: any[] };
}
export interface RecentTable { table: string; source_id: string; attribution: string; fields: string[]; windows: Record<string, { since: string; n: number; rows: any[][] }> }

const n = (v: number, one: string, many: string) => `${v.toLocaleString("it-IT")} ${v === 1 ? one : many}`;

/** One line of counts; a zero is left out, and nothing at all is said to be nothing. */
export function recentLine(w: RecentWindow | undefined, tables: { short: string; n: number }[]): string {
  if (!w) return "nessun dato";
  const parts = [
    w.new.n ? n(w.new.n, "evento nuovo", "eventi nuovi") : "",
    w.updated.n ? n(w.updated.n, "aggiornato", "aggiornati") : "",
    w.withdrawn.n ? n(w.withdrawn.n, "ritirato", "ritirati") : "",
    ...tables.filter((t) => t.n).map((t) => `${t.n.toLocaleString("it-IT")} ${t.short}`)].filter(Boolean);
  return parts.join(" · ") || "nessun cambiamento";
}

/** "{vendor} {product}" with the fields of one row; an absent field is left out. */
export function fill(pattern: string, fields: string[], row: any[], enc: (s: string) => string = (s) => s): string {
  return pattern.replace(/\{([a-z_]+)\}/g, (_, f) => { const v = row[fields.indexOf(f)]; return v == null ? "" : enc(String(v)); }).replace(/\s+/g, " ").trim();
}
