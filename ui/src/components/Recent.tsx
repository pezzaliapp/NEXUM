// WHAT CHANGED LATELY (2026-12-31): new, updated and withdrawn events and the rows a register gained, over the last 24
// hours or 7 days of the data (never of the reader's clock). One line of counts, the lists on demand. Fixed rules in the
// API layer (recent_changes_of); this file only shows them. Words of the registers: config/recent.json.

import { useState } from "react";
import CFG from "../config/recent.json";
import { call } from "../lib/api";
import { dayLabel } from "../lib/period";
import { fill, recentLine, type RecentTable, type RecentWindow } from "../lib/recent";
import { S } from "../lib/strings";
import { head } from "../lib/summary";
import { store, useStore } from "../store";
import { useFetch } from "./common";
import { EventLine } from "./Highlights";

const WORDS = CFG as Record<string, any>;

function Group({ title, n, items, note, line, id, first, order = S.recent.more }: { title: string; n: number; items: any[]; note?: string; id: string; first?: string; order?: (n: number) => string; line?: (r: any) => string }) {
  if (!n && !note) return null;
  return (
    <div data-testid={`recent-${id}`}>
      <div className="hl-h">{title} · {n.toLocaleString("it-IT")}</div>
      {first && <p className="xs dim">{first}</p>}
      {items.length > 0 && <ul className="hl-list">{items.map((r) => (
        <EventLine key={r.$ref} id={r.$ref} h={r.head} text={line?.(r)} />))}</ul>}
      {n > items.length && items.length > 0 && <p className="xs faint">{order(items.length)}</p>}
      {note && <p className="xs faint">{note}</p>}
    </div>);
}

export function Recent() {
  const wv = useStore((s) => s.worldVersion);
  const types = useStore((s) => s.types);
  const [days, setDays] = useState<"1" | "7">("1");
  const r = useFetch(JSON.stringify(["recent", wv]), () => call<any>("/recent-changes", undefined, { channel: "recent" })
    .then((x) => ({ ...x, data: store.normalize(x.data) })));
  const d = r.data?.data;
  if (!d?.end_ms) return null;                    // not available (or an older snapshot): nothing is said
  const w: RecentWindow = d.windows[days];
  const tables = (d.tables as RecentTable[]).filter((t) => WORDS[t.table]);
  return (
    <details className="hl-changes-fold recent" data-testid="recent">
      <summary><span className="hl-h">{S.recent.title} · {S.recent.span[days]}</span>
        <span className="recent-line" data-testid="recent-line">{recentLine(w, tables.map((t) => ({ short: WORDS[t.table].short, n: t.windows[days].n })))}</span></summary>
      <div className="seg" role="group" aria-label={S.recent.title}>
        {(["1", "7"] as const).map((k) => <button key={k} type="button" aria-pressed={days === k} onClick={() => setDays(k)}>{S.recent.span[k]}</button>)}
      </div>
      <p className="xs dim">{S.recent.until(dayLabel(d.end_ms))}</p>
      <Group id="new" title={S.recent.new} n={w.new.n} items={w.new.items} note={w.new.late ? S.recent.late(w.new.late) : undefined}
        first={w.new.types.length > 1 ? w.new.types.map(([t, k]) => `${types.get(t)?.label ?? t} ${k.toLocaleString("it-IT")}`).join(" · ") : undefined} />
      <Group id="updated" title={S.recent.updated} n={w.updated.n} items={w.updated.items} line={(x) => S.recent.change(head([x.change[0]]), head([x.change[1]]))} />
      <Group id="withdrawn" title={S.recent.withdrawn} n={w.withdrawn.n} items={w.withdrawn.items} order={S.recent.moreLast} note={w.withdrawn.n ? S.recent.withdrawnNote : undefined} />
      {tables.map((t) => {
        const c = WORDS[t.table], x = t.windows[days];
        if (!x.n) return null;
        return (
          <div key={t.table} data-testid={`recent-${t.table}`}>
            <div className="hl-h">{c.label} · {x.n.toLocaleString("it-IT")}</div>
            <ul className="hl-list">{x.rows.map((row) => (
              <li key={fill(`{${c.id}}`, t.fields, row)} className="recent-row">
                <a className="record-link" target="_blank" rel="noopener noreferrer" href={fill(c.page, t.fields, row, encodeURIComponent)}>{fill(`{${c.id}}`, t.fields, row)} ↗</a> {fill(c.title, t.fields, row)}
                <div className="xs dim">{fill(c.text, t.fields, row)} · {S.recent.added(dayLabel(Date.parse(fill(`{${c.date}}`, t.fields, row))))}</div>
              </li>))}</ul>
            {x.n > x.rows.length && <p className="xs faint">{S.recent.moreRows(x.rows.length)}</p>}
            <p className="xs faint">Fonte: {t.attribution}</p>
          </div>);
      })}
      <p className="xs faint">{S.recent.note}</p>
    </details>);
}
