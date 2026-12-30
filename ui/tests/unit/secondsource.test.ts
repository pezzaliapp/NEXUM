// Is an event also in the table of a second source? With the real limits of config/secondsource.json (earthquakes).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { compare as cmp, distanceKm, type Row, type Window } from "../../src/lib/secondsource.ts";

const CFG = JSON.parse(readFileSync(new URL("../../src/config/secondsource.json", import.meta.url), "utf8"))["seismic.earthquake"];
const compare = (o: any, rows: Row[], w: Window[]) => cmp(o, rows, w, CFG);
const T = Date.parse("2026-11-30T23:29:37.370Z"), H = 3_600_000;
const W: Window[] = [[Date.parse("2026-11-01Z"), Date.parse("2026-12-01Z"), 4.3, Date.parse("2026-12-30Z")]];
const row = (dt: number, lat: number, lon: number, id: string): Row => [T + dt * 1000, lat, lon, 10, 5.15, "mb", id];
const Q = { t: T + 1000, lat: -20.5, lon: -173.3, value: 5.1 };

test("the same event, the nearest of two candidates", () => {
  const v = compare(Q, [row(-14, -20.9, -173.9, "far"), row(0, -20.478, -173.36, "gfz2026xswh")], W);
  assert.equal(v.kind, "confirmed");
  if (v.kind === "confirmed") { assert.equal(v.id, "gfz2026xswh"); assert.equal(v.seconds, 1); assert.ok(v.km > 5 && v.km < 8); }
});
test("the limits: 16 s and 100 km", () => {
  assert.equal(compare(Q, [row(17, -20.5, -173.3, "a")], W).kind, "confirmed");
  assert.equal(compare(Q, [row(17.1, -20.5, -173.3, "a")], W).kind, "absent");
  assert.equal(compare(Q, [row(1, -21.45, -173.3, "a")], W).kind, "absent");
});
test("across the 180° meridian the distance is the short one", () => {
  assert.ok(distanceKm(0, 179.9, 0, -179.9) < 23);
  assert.equal(compare({ ...Q, lon: 179.95 }, [row(1, -20.5, -179.95, "a")], W).kind, "confirmed");
});
test("not compared is never said to be missing: other period, below the value asked, too recent, nothing downloaded", () => {
  assert.equal(compare({ ...Q, t: Date.parse("2019-01-01Z") }, [], W).kind, "outside");
  assert.equal(compare({ ...Q, value: 4.2 }, [], W).kind, "outside");
  assert.equal(compare({ ...Q, value: null }, [], W).kind, "outside");
  assert.equal(compare(Q, [], []).kind, "outside");
  assert.equal(compare(Q, [], [[W[0][0], W[0][1], 4.3, Q.t + 2 * H]]).kind, "pending");
  assert.equal(compare(Q, [], [[W[0][0], W[0][1], 4.3, Q.t + 4 * H]]).kind, "absent");
});
test("every verdict has its words, and an absence is never a denial", () => {
  for (const k of ["title", "titleConfirmed", "confirmed", "absent", "pending", "outside", "error"]) assert.ok(CFG[k]);
  assert.match(CFG.absent, /Non è una smentita/);
});
