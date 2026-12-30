// PUBLIC REGISTERS (2026-12-30): how old the published copy of a register is, and what may be concluded from it.
// The date is the last time the source confirmed the register (the source's last success), not the day its content last
// changed (fetched_ms: a register that did not change keeps its old file). Pure functions; `stale` = the app's staleDays.

import { dayLabel } from "./period.ts";

interface SrcState { source_id: string; health: string; last_success_ms: number | null }
interface TableMeta { source_id?: string; fetched_ms?: number | null; last_answer_refused?: boolean }
export interface RegisterState { asOfMs: number | null; warn: string | null }

export function registerState(t: TableMeta, sources: SrcState[] | undefined, stale: (s: SrcState) => number | null): RegisterState {
  const s = sources?.find((x) => x.source_id === t.source_id);
  const asOfMs = (t.last_answer_refused ? null : s?.last_success_ms) ?? t.fetched_ms ?? null;
  const from = asOfMs != null ? `dati del ${dayLabel(asOfMs)}` : "data dei dati non nota";
  if (s?.health === "suspended") return { asOfMs, warn: `fonte sospesa dopo errori ripetuti: ${from}` };
  if (t.last_answer_refused || s?.health === "degraded" || s?.health === "failed") return { asOfMs, warn: `ultimo aggiornamento non riuscito: ${from}` };
  const d = s ? stale(s) : null;
  if (d != null) return { asOfMs, warn: `elenco non aggiornato da ${d} giorni: ${from}` };
  return { asOfMs, warn: asOfMs == null ? from : null };
}

/** The answer of the Tor lookup: an old list never gives a plain yes or no. */
export function torAnswer(listed: boolean, r: RegisterState): string {
  if (!r.warn) return listed ? "sì" : "no";
  const when = r.asOfMs != null ? ` del ${dayLabel(r.asOfMs)}` : "";
  return `${listed ? "presente" : "assente"} nell'elenco${when}: non dice se lo è oggi`;
}
