// The published copy of a register says its day; an old one never gives a plain yes or no.
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerState, torAnswer } from "../../src/lib/registers.ts";

const OCT = Date.parse("2026-10-04T19:02Z"), DEC = Date.parse("2026-12-30T04:00Z");
const src = (last: number | null, health = "ok") => [{ source_id: "tor.exits", health, last_success_ms: last }];
const T = { source_id: "tor.exits", fetched_ms: OCT };
const fresh = () => null, old = () => 86;

test("a list confirmed today: its day is the last check, not the day its content changed; plain answers", () => {
  const r = registerState(T, src(DEC), fresh);
  assert.deepEqual(r, { asOfMs: DEC, warn: null });
  assert.equal(torAnswer(true, r), "sì");
  assert.equal(torAnswer(false, r), "no");
});

test("the list of 4 October read on 30 December: said, and no plain answer", () => {
  const r = registerState(T, src(OCT), old);
  assert.equal(r.warn, "elenco non aggiornato da 86 giorni: dati del 4 ott 2026");
  assert.equal(torAnswer(false, r), "assente nell'elenco del 4 ott 2026: non dice se lo è oggi");
  assert.equal(torAnswer(true, r), "presente nell'elenco del 4 ott 2026: non dice se lo è oggi");
});

test("a refused answer: the date is the good file's, although the source's health is ok", () => {
  const r = registerState({ ...T, last_answer_refused: true }, src(DEC), fresh);
  assert.equal(r.asOfMs, OCT);
  assert.match(r.warn!, /non riuscito: dati del 4 ott 2026/);
});

test("suspended, degraded, and no date at all are said", () => {
  assert.match(registerState(T, src(OCT, "suspended"), old).warn!, /sospesa/);
  assert.match(registerState(T, src(OCT, "degraded"), fresh).warn!, /non riuscito/);
  assert.match(registerState({}, undefined, fresh).warn!, /non nota/);
});
