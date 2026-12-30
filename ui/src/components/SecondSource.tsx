// The lines of an event's card that say whether a second, independent source has it (lib/secondsource.ts; words, limits
// and table: config/secondsource.json, by event type).
import { call } from "../lib/api";
import CFG from "../config/secondsource.json";
import { num } from "../lib/format";
import { compare } from "../lib/secondsource";
import { useFetch } from "./common";

export function SecondSource({ type, t, lat, lon, properties }: { type: string; t: number; lat: number; lon: number; properties: any }) {
  const c = (CFG as Record<string, any>)[type];
  const r = useFetch(c ? `second-${c.table}` : null, () => call<any>(`/tables/${c.table}`, undefined, { channel: `second-${c.table}` }));
  const d = r.data?.data;
  if (!c || !d) return c && r.error ? <p className="xs dim conn-pad" data-testid="second-source" data-verdict="error">{c.error}</p> : null;
  const v = compare({ t, lat, lon, value: properties?.[c.property] ?? null }, d.rows, d.notes?.windows ?? [], c);
  const text = v.kind !== "confirmed" ? c[v.kind] : c.confirmed
    .replace("{value}", v.value != null ? c.value.replace("{v}", num(Math.round(v.value * 10) / 10)) : "")
    .replace("{km}", num(Math.round(v.km))).replace("{seconds}", num(Math.round(v.seconds)));
  return (
    <section className="facts" data-testid="second-source" data-verdict={v.kind}>
      <div className="conn-h">{v.kind === "confirmed" ? c.titleConfirmed : c.title}</div>
      <p className="facts-line">{text}</p>
      <p className="facts-src xs dim">Fonte: {d.attribution}
        {v.kind === "confirmed" && <> · <a href={c.page.replace("{v}", encodeURIComponent(v.id))} target="_blank" rel="noopener noreferrer" className="record-link">{v.id} ↗</a></>}</p>
    </section>);
}
