"""SECOND SOURCE FOR EARTHQUAKES (2026-12-30): the GEOFON bulletin, on a loopback server — never the real service. The
line format is the real one (header and a real line of 30 November 2026)."""

import dataclasses
import datetime as dt
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import threading
import types
import urllib.parse

import pytest

from connectors import geofon_events as gf
from nexum.api.server import Service
from nexum.core import db as dbm
from nexum.core.pipeline import Nexum
from nexum.core.raw import RawStore
from nexum.core.registry import admissible, load_source
from nexum.core.scheduler import SchedulerError
from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("nexum_events_pipeline_geofon", ROOT / ".github" / "nexum-events" / "pipeline.py")
pipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipe)

HEAD = ("#EventID|Time|Latitude|Longitude|Depth/km|Author|Catalog|Contributor|ContributorID|MagType|Magnitude|MagAuthor|"
        "EventLocationName|EventType")
REAL = "gfz2026xswh|2026-11-30T23:29:37.37|-20.478|-173.36|10.0|||GFZ|gfz2026xswh|mb|5.15||Tonga Islands|earthquake"
SRC = load_source(ROOT / "sources_live" / "gfz.geofon.toml")
TODAY = dt.date(2026, 12, 30)


def text(*lines):
    return "\n".join((HEAD, *lines)).encode() + b"\n"


def line(i, t, agency="GFZ", kind="earthquake"):
    return f"{i}|{t}|10.0|20.0|10.0|||{agency}|{i}|mb|5.0||Somewhere|{kind}"


def test_free_without_a_key_and_only_in_the_daily_publish():
    assert SRC.auth == "none" and admissible(SRC, allow_fixture=False)[0] and SRC.license_id == "CC-BY-4.0"
    assert urllib.parse.urlsplit(gf.URL).netloc in SRC.allowed_hosts
    assert pipe.GEOFON in pipe.PUBLISH_ONLY and pipe.GEOFON not in pipe.PHASE1
    assert gf.describe()["produces"] == [] and list(gf.parse(text(REAL), {})) == []


def test_windows_open_every_day_closed_once_the_newest_first():
    keys = [r.resource_key for r in gf.plan("incremental", {}, SRC, TODAY)]
    assert keys[:3] == ["month:2026-12", "month:2026-11", "month:2026-10"] and len(keys) == 2 + gf.OLD_PER_RUN
    state, runs = {}, 0
    while True:
        reqs = gf.plan("incremental", state, SRC, TODAY)
        runs += 1
        for r in reqs:
            state = gf.next_state(state, r, {"usable": True}, TODAY)
        if len(reqs) == 2:
            break
    # on 30 December November is still open (it ended 29 days ago): 10 months and 22 half years are closed
    assert [r.resource_key for r in reqs] == ["month:2026-12", "month:2026-11"] and len(state["windows_done"]) == 10 + 22 and runs == 4
    # not on the first of the month (204, no data yet); December stays open for 30 days, across the year
    assert [r.resource_key for r in gf.plan("incremental", state, SRC, dt.date(2027, 1, 1))] == ["month:2026-12", "month:2026-11"]
    nov = types.SimpleNamespace(resource_key="month:2026-11")               # asked a last time, then closed
    state = gf.next_state(state, nov, {"usable": True}, dt.date(2027, 1, 1))
    assert [r.resource_key for r in gf.plan("incremental", state, SRC, dt.date(2027, 1, 2))] == ["month:2027-01", "month:2026-12"]
    dec = gf.plan("incremental", state, SRC, TODAY)[0]
    assert "starttime=2026-12-01&endtime=2027-01-01&minmagnitude=4.3" in dec.url
    # a closed window whose answer was not the bulletin is asked again
    assert "windows_done" not in gf.next_state({}, types.SimpleNamespace(resource_key="half:2020-1"), {"usable": False}, TODAY)


def test_usable():
    assert gf.usable(text(REAL))
    for bad in (None, b"", b"<html>x</html>", text(), text(REAL)[:-60], b"Error 503", b"\xff\xfe", b"#EventID|Time\na|b\n"):
        assert gf.usable(bad) is False, bad


def test_table_only_gfz_earthquakes_the_last_download_wins():
    u = f"{gf.URL}?format=text&starttime=2026-11-01&endtime=2026-12-01&minmagnitude=4.3"
    old = ("k", text(line("a", "2026-11-02T00:00:00.5")), 100, u)
    new = ("k", text(REAL, line("a", "2026-11-02T00:00:01.5"), line("n", "2026-11-03T00:00:00", agency="NEIC"),
                     line("q", "2026-11-03T00:00:00", kind="quarry blast"), line("z", "not a time")), 200, u)
    t = gf.table([new, old])
    assert [r[6] for r in t["rows"]] == ["a", "gfz2026xswh"]
    assert t["rows"][0][0] == 1_793_577_601_500
    assert t["rows"][1][1:6] == [-20.48, -173.36, 10.0, 5.15, "mb"]
    assert t["notes"]["windows"][0][2:] == [4.3, 100] and gf.table([])["rows"] == []


class Handler(http.server.BaseHTTPRequestHandler):
    month, status = b"", 200

    def log_message(self, *a):
        pass

    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        body = Handler.month if q["starttime"] == Handler.current else text(line("w" + q["starttime"].replace("-", ""), q["starttime"] + "T00:00:00"))
        self.send_response(Handler.status)
        self.end_headers()
        if Handler.status == 200:
            self.wfile.write(body)


def test_through_the_core_a_bad_answer_keeps_the_last_good_bulletin(tmp_path, monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = f"127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(gf, "URL", f"http://{host}/query")
    monkeypatch.setattr(gf, "_utc_today", lambda: TODAY)
    monkeypatch.setattr(pipe, "LIVE", tmp_path)
    src = dataclasses.replace(SRC, allowed_hosts=[host])
    Handler.current, Handler.status, Handler.month = "2026-12-01", 200, text(line("dec1", "2026-12-20T00:00:00"))
    conn = dbm.connect(str(tmp_path / "nexum.db"))
    dbm.create_schema(conn)
    conn.execute("INSERT INTO source(source_id) VALUES(?)", (src.id,))
    raw, t = RawStore(tmp_path / "raw"), [1_798_600_000.0]
    nx = Nexum.__new__(Nexum)
    nx.cfg, nx.conn, nx.raw, nx.sources, nx.root = types.SimpleNamespace(allow_fixture=False), conn, raw, {src.id: src}, ROOT
    nx.clock, nx.sleep, nx.opener, nx.run_id = lambda: t[0], lambda s: t.__setitem__(0, t[0] + s), None, "r"

    def day():
        t[0] += 86400
        return nx.fetch([src.id])[src.id]

    def ids():
        svc = types.SimpleNamespace(sources={src.id: src}, cfg=types.SimpleNamespace(db_path=str(tmp_path / "nexum.db")),
                                    raw=types.SimpleNamespace(store=raw))
        return [r[6] for r in Service.published_table(svc, "quakes2")["data"]["rows"]]

    def refused():
        return pipe.unusable_payloads(tmp_path / "nexum.db", [src.id])
    try:
        assert day()["requests"] == 14 and "dec1" in ids() and refused() == []
        assert [day()["requests"] for _ in range(3)] == [14, 10, 2] and len(ids()) == 34       # 11 months, 22 half years, December
        Handler.month = b"<html>maintenance</html>"
        day()
        assert "dec1" in ids() and len(ids()) == 34 and refused() == [src.id]
        code = ("import sys, pathlib; sys.path[0] = sys.argv[1]; import pipeline as p; d = pathlib.Path(sys.argv[2]); p.LIVE = d; "
                "print(p.unusable_payloads(d / 'nexum.db', [p.GEOFON]))")                   # as on GitHub: run as a script
        r = subprocess.run([sys.executable, "-c", code, str(ROOT / ".github" / "nexum-events"), str(tmp_path)], cwd=tmp_path,
                           env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, capture_output=True, text=True)
        assert r.stdout.strip() == "['gfz.geofon']", r.stderr
        Handler.month = text(line("dec1", "2026-12-20T00:00:00"), line("dec2", "2026-12-21T00:00:00"))
        day()
        assert "dec2" in ids() and refused() == []
        Handler.status = 403
        with pytest.raises(SchedulerError):
            day()
        assert "dec2" in ids()
    finally:
        srv.shutdown()
        srv.server_close()
    json.dumps(ids())
