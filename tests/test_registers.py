"""PUBLIC REGISTERS (2026-12-30): CISA KEV, OFAC SDN and the Tor exit list in the daily publish, on a loopback server —
never the real sources. A bad answer never replaces the last good register, is said by the table and by the pipeline,
and one register failing never stops the others."""

import dataclasses
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import threading
import types

import pytest

from connectors import registers as rg
from nexum.api.server import Service
from nexum.core import db as dbm
from nexum.core.pipeline import Nexum
from nexum.core.raw import RawStore
from nexum.core.registry import admissible, load_source
from nexum.core.scheduler import SchedulerError
from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("nexum_events_pipeline_reg", ROOT / ".github" / "nexum-events" / "pipeline.py")
pipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipe)

KEV, SDN, TOR = "us.cisa_kev", "us.ofac_sdn", "tor.exits"
TABLE = {KEV: "kev", SDN: "sanctions", TOR: "torexits"}
PATHS = {KEV: "/known_exploited_vulnerabilities.json", SDN: "/sdn.csv", TOR: "/torbulkexitlist"}
HTML = b"<html><body>Access denied</body></html>"


def kev(n=1200, day="2026-12-29"):
    return json.dumps({"catalogVersion": day, "count": n, "vulnerabilities": [
        {"cveID": f"CVE-2026-{i:05}", "vendorProject": "V", "product": "P", "dateAdded": day} for i in range(n)]}).encode()


def sdn(n=5200):
    rows = [f'{i},"NAME {i}",{chr(34) + "individual" + chr(34) if i % 2 else "-0- "},"PRG",-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- ,-0- ' for i in range(1, n + 1)]
    return ("\r\n".join(rows) + "\r\n\x1a").encode()


def tor(n=300, net=10):
    return "\n".join(f"{net}.0.{i // 250}.{i % 250}" for i in range(n)).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    body = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        b = Handler.body[next(s for s, p in PATHS.items() if p == self.path)]
        self.send_response(b if isinstance(b, int) else 200)
        self.end_headers()
        if not isinstance(b, int):
            self.wfile.write(b)


@pytest.fixture
def world(tmp_path, monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = f"127.0.0.1:{srv.server_port}"
    Handler.body = {KEV: kev(), SDN: sdn(), TOR: tor()}
    monkeypatch.setattr(rg, "URLS", {s: f"http://{host}{p}" for s, p in PATHS.items()})
    srcs = {s: dataclasses.replace(load_source(ROOT / "sources_live" / f"{s}.toml"), allowed_hosts=[host]) for s in PATHS}
    conn = dbm.connect(str(tmp_path / "nexum.db"))
    dbm.create_schema(conn)
    for s in srcs:
        conn.execute("INSERT INTO source(source_id) VALUES(?)", (s,))
    raw, t = RawStore(tmp_path / "raw"), [1_798_600_000.0]
    monkeypatch.setattr(pipe, "LIVE", tmp_path)
    nx = Nexum.__new__(Nexum)
    nx.cfg, nx.conn, nx.raw, nx.sources, nx.root = types.SimpleNamespace(allow_fixture=False), conn, raw, srcs, ROOT
    nx.clock, nx.sleep, nx.opener, nx.run_id = lambda: t[0], lambda s: t.__setitem__(0, t[0] + s), None, "r"

    def day(hours=24):
        t[0] += hours * 3600
        out = {}
        for s in PATHS:
            try:
                out[s] = nx.fetch([s])[s]
            except SchedulerError as e:
                out[s] = {"raised": str(e)}
        return out

    def table(s):
        svc = types.SimpleNamespace(sources=srcs, cfg=types.SimpleNamespace(db_path=str(tmp_path / "nexum.db")),
                                    raw=types.SimpleNamespace(store=raw))
        return Service.published_table(svc, TABLE[s])["data"]
    yield types.SimpleNamespace(dir=tmp_path, day=day, table=table, refused=lambda: pipe.unusable_payloads(tmp_path / "nexum.db", pipe.REGISTERS))
    srv.shutdown()
    srv.server_close()


def test_in_the_daily_publish_only_free_and_without_a_key():
    assert pipe.REGISTERS == (KEV, SDN, TOR) and not set(pipe.REGISTERS) & set(pipe.PHASE1)
    for s in pipe.REGISTERS:
        m = load_source(ROOT / "sources_live" / f"{s}.toml")
        assert m.auth == "none" and admissible(m, allow_fixture=False)[0] and s in pipe.PUBLISH_ONLY
        assert m.min_interval_s <= 43200                 # a run some hours late never makes the next day's one skip it
        assert rg.URLS[s].split("/")[2] in m.allowed_hosts


def test_usable():
    assert all(map(rg.usable, (kev(), sdn(), tor(), tor() + b"\n2001:db8::1")))
    assert rg.usable(sdn().replace(b"NAME 7\"", b"NAME\x85 7\"")) and rg.usable(sdn() + b"\nodd line\n")   # an odd byte or line
    assert rg.usable(b"Registry,Assignment,Organization Name,Organization Address\n" + b"MA-L,001A2B,X,Y\n" * 10000)
    for bad in (None, b"", b"\n", HTML, b'{"error": 1}', b"[1]", b'{"vulnerabilities": [1]}', kev()[:-50], kev(3), sdn(20),
                tor(5), tor() + b"\nerror", b"Service unavailable", b"\x00\xff\x00"):
        assert rg.usable(bad) is False, bad and bad[:30]


def test_every_day_the_new_registers_and_never_individuals(world):
    world.day()
    assert len(world.table(KEV)["rows"]) == 1200 and len(world.table(TOR)["rows"]) == 300
    assert len(world.table(SDN)["rows"]) == 2600 and {r[2] for r in world.table(SDN)["rows"]} == {"ente"}
    Handler.body.update({KEV: kev(1201, "2026-12-30"), TOR: tor(net=11)})
    assert all(v["requests"] == 1 for v in world.day(16).values())          # also when the run before was 8 hours late
    assert len(world.table(KEV)["rows"]) == 1201 and world.table(TOR)["rows"][0][0].startswith("11.")
    assert world.refused() == [] and "last_answer_refused" not in world.table(KEV)


@pytest.mark.parametrize("bad", [HTML, b"", b"{}"])
def test_a_bad_answer_keeps_the_last_good_register_and_is_said(world, bad):
    world.day()
    good = {s: world.table(s)["rows"] for s in PATHS}
    Handler.body = dict.fromkeys(PATHS, bad)
    world.day()
    for s in PATHS:
        assert world.table(s)["rows"] == good[s] and world.table(s)["last_answer_refused"] is True
    assert world.refused() == list(pipe.REGISTERS)
    Handler.body = {KEV: kev(), SDN: sdn(), TOR: tor()}                      # the same good files again: no longer refused
    world.day()
    assert world.refused() == [] and "last_answer_refused" not in world.table(TOR)
    assert world.table(TOR)["rows"] == good[TOR]


def test_one_register_failing_never_stops_the_others(world):
    world.day()
    Handler.body.update({KEV: 403, TOR: tor(net=12)})
    out = world.day()
    assert "HTTP 403" in out[KEV]["raised"] and out[SDN]["requests"] == out[TOR]["requests"] == 1
    assert len(world.table(KEV)["rows"]) == 1200 and world.table(TOR)["rows"][0][0].startswith("12.")


def test_the_check_works_when_the_pipeline_is_run_as_a_script(world):
    """As on GitHub: python3 .github/nexum-events/pipeline.py has its own folder on the path, not the project's
    (the first preview, 2026-12-30, stopped with "No module named 'connectors'")."""
    world.day()
    Handler.body[TOR] = HTML
    world.day()
    folder = ROOT / ".github" / "nexum-events"
    code = ("import sys, pathlib; sys.path[0] = sys.argv[1]; import pipeline as p; d = pathlib.Path(sys.argv[2]); p.LIVE = d; "
            "print(p.unusable_payloads(d / 'nexum.db', p.REGISTERS))")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-c", code, str(folder), str(world.dir)], cwd=world.dir, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "['tor.exits']"
