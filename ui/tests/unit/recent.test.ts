// The wording of "Cosa è cambiato": counts as given, zeros left out, absent fields left out.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fill, recentLine } from "../../src/lib/recent.ts";

const w = (n: number, u: number, x: number): any => ({ start_ms: 0, new: { n, late: 0, types: [], items: [] }, updated: { n: u, items: [] }, withdrawn: { n: x, items: [] } });

test("the line: singular, plural, zeros left out", () => {
  assert.equal(recentLine(w(23, 1, 2), [{ short: "falle software", n: 3 }]), "23 eventi nuovi · 1 aggiornato · 2 ritirati · 3 falle software");
  assert.equal(recentLine(w(1, 0, 0), [{ short: "falle software", n: 0 }]), "1 evento nuovo");
  assert.equal(recentLine(w(0, 0, 0), []), "nessun cambiamento");
  assert.equal(recentLine(undefined, []), "nessun dato");
});
test("a register's row, with the real configuration", () => {
  const c = JSON.parse(readFileSync(new URL("../../src/config/recent.json", import.meta.url), "utf8")).kev;
  const f = ["id", "vendor", "product", "name", "added"], row = ["CVE-2026-1", "Acme", null, "Acme flaw", "2026-12-30"];
  assert.equal(fill(c.title, f, row), "Acme");
  assert.equal(fill(c.page, f, row, encodeURIComponent), "https://www.cve.org/CVERecord?id=CVE-2026-1");
  assert.equal(fill(`{${c.date}}`, f, row), "2026-12-30");
});
