"""THE SEA IN THE DAILY PUBLISH (2026-12-31): Argo, NOAA NDBC and the Irish buoys, through the Core on a loopback server —
never a real source. One position a month per float, the days missed read back, a bad answer never replaces good data,
NDBC's catalogue never read by the daily run."""

import dataclasses
import datetime as dt
import http.server
import importlib.util
import threading
import types
import urllib.parse

import pytest

from connectors import argo, marine_ie, ndbc
from nexum.api.server import Service
from nexum.core.pipeline import Config, Nexum
from nexum.core.registry import admissible, load_source
from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("nexum_events_pipeline_sea", ROOT / ".github" / "nexum-events" / "pipeline.py")
pipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipe)
FIX = ROOT / "fixtures" / "ocean"
HEAD = ("platform_number,time,latitude,longitude,pres,temp,psal,data_mode,temp_qc,psal_qc,position_qc\n"
        ",UTC,degrees_north,degrees_east,decibar,degree_Celsius,PSU,,,,\n")
HTML = b"<html><body>Service unavailable</body></html>"


def day(*rows):
    return (HEAD + "".join(f"{w},{t}T05:00:00Z,{lat},{lon},5,{temp},38.1,R,1,1,1\n" for w, t, lat, lon, temp in rows)).encode()


def test_only_free_sources_and_the_two_left_out():
    assert pipe.SEA == ("argo.ifremer", "noaa.ndbc", "marine_ie.iwbn")
    for s in pipe.SEA:
        m = load_source(ROOT / "sources_live" / f"{s}.toml")
        assert m.auth == "none" and admissible(m, allow_fixture=False)[0] and m.min_interval_s <= 43200
        assert s in pipe.PUBLISH_ONLY and s in pipe.CHECKED and s not in pipe.PHASE1
    assert not {"noaa.coops", "ispra.rmn"} & {*pipe.PHASE1, *pipe.PUBLISH_ONLY}


def test_argo_days_first_run_every_day_and_after_a_gap():
    keys = lambda last, t: [r.resource_key[5:15] for r in argo.plan("incremental", {"last_day": last} if last else {}, None, t)]
    t = dt.date(2026, 12, 31)
    assert len(keys(None, t)) == 15 and keys(None, t)[0] == "2026-12-17"
    assert keys("2026-12-31", t) == keys("2026-12-30", t) == ["2026-12-29", "2026-12-30", "2026-12-31"]
    assert keys("2026-12-28", t) == [f"2026-12-{d}" for d in (27, 28, 29, 30, 31)]
    assert len(keys("2026-10-09", t)) == 15
    r = types.SimpleNamespace(resource_key="argo_2026-12-30.csv")
    assert argo.next_state({}, r, {"usable": True}) == {"last_day": "2026-12-30"}
    assert argo.next_state({"last_day": "2026-12-31"}, r, {"usable": True}) == {"last_day": "2026-12-31"}
    assert argo.next_state({}, r, {"usable": False}) == {}


def test_ndbc_the_daily_run_never_reads_the_catalogue():
    assert [r.resource_key for r in ndbc.plan("incremental", {}, None)] == ["ndbc_latest_obs.txt"]
    assert len(ndbc.plan("backfill", {}, None)) == 2


def test_usable():
    cat = b"<stations>" + b'<station id="1" owner="NDBC"/>' * 200 + b"</stations>"
    head = b"#STN LAT LON YYYY MM DD hh mm WTMP\n"
    obs = head + b"".join(b"S%04d 1 2 2026 12 31 10 00 20.0\n" % i for i in range(200))
    assert ndbc.usable(cat) and ndbc.usable(obs)
    assert argo.usable((FIX / "argo_day.csv").read_bytes()) and marine_ie.usable((FIX / "marine_ie_latest.csv").read_bytes())
    for m in (argo, ndbc, marine_ie):
        assert not any(map(m.usable, (None, b"", HTML, b"Error {code=404;}", b"\xff\x00")))
    assert not ndbc.usable(cat[:-20]) and not ndbc.usable(head) and not argo.usable(HEAD.encode())


class Handler(http.server.BaseHTTPRequestHandler):
    days = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        q = urllib.parse.unquote(self.path)
        b = Handler.days.get(q.split("d0=")[1][:10]) or day(("1000001", "2026-11-01", 1, 1, 9))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b)


@pytest.fixture
def world(tmp_path, monkeypatch):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host = f"127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(argo, "ERDDAP", f"http://{host}/a?d0={{d0}}&d1={{d1}}")
    today, plan = [dt.date(2026, 12, 30)], argo.plan
    monkeypatch.setattr(argo, "plan", lambda mode, state, source: plan(mode, state, source, today[0]))
    monkeypatch.setattr(pipe, "LIVE", tmp_path / "w")
    src = tmp_path / "sources"
    src.mkdir()
    (src / "argo.ifremer.toml").write_text((ROOT / "sources_live" / "argo.ifremer.toml").read_text())
    cfg = Config(str(ROOT), str(tmp_path / "w" / "nexum.db"), str(tmp_path / "w" / "raw"), [str(src)], ["vocab_live"], [])
    t = [0.0]
    nx = Nexum(cfg, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
    nx.sources["argo.ifremer"] = dataclasses.replace(nx.sources["argo.ifremer"], allowed_hosts=[host])

    def run(y, m, d):
        today[0] = dt.date(y, m, d)
        t[0] = dt.datetime(y, m, d, 4, tzinfo=dt.timezone.utc).timestamp()
        n = nx.fetch(["argo.ifremer"])["argo.ifremer"]["requests"]
        nx.process()
        return n

    def at(wmo):
        return tuple(nx.conn.execute("SELECT o.lon, o.lat FROM object o JOIN identifier i ON i.entity_id=o.object_id "
                                     "WHERE i.scheme='wmo' AND i.value=?", (wmo,)).fetchone())

    def rows():
        svc = types.SimpleNamespace(sources=nx.sources, cfg=cfg, raw=nx.raw if hasattr(nx.raw, "store") else types.SimpleNamespace(store=nx.raw))
        return {r[1]: r for r in Service.published_table(svc, "ocean_argo")["data"]["rows"]}
    yield types.SimpleNamespace(run=run, at=at, rows=rows, nx=nx, refused=lambda: pipe.unusable_payloads(cfg.db_path, ["argo.ifremer"]))
    srv.shutdown()
    srv.server_close()


def test_a_float_moves_on_the_map_once_a_month_and_its_sample_is_always_the_latest(world):
    Handler.days = {"2026-12-18": day(("2900001", "2026-12-18", 40.0, 5.0, 14.0)),
                    "2026-12-28": day(("2900001", "2026-12-28", 40.2, 5.2, 13.5))}
    assert world.run(2026, 12, 30) == 15
    assert world.at("2900001") == (5.0, 40.0)                                   # December: the first profile read
    assert world.rows()["2900001"][2:6] == ["2026-12-28T05:00Z", 5.2, 40.2, 13.5]    # the card: the latest, where it was
    n = world.nx.conn.execute("SELECT COUNT(*) FROM record").fetchone()[0]

    Handler.days["2026-12-31"] = day(("2900001", "2026-12-31", 40.3, 5.3, 13.4))
    assert world.run(2026, 12, 31) == 3
    assert world.at("2900001") == (5.0, 40.0) and world.rows()["2900001"][5] == 13.4
    assert world.nx.conn.execute("SELECT COUNT(*) FROM record").fetchone()[0] == n       # no new record in the month

    Handler.days["2027-01-07"] = day(("2900001", "2027-01-07", 40.6, 5.6, 13.0))
    assert world.run(2027, 1, 7) == 9                                           # a week without runs: read back
    assert world.at("2900001") == (5.6, 40.6)
    assert world.nx.conn.execute("SELECT COUNT(*) FROM object WHERE type='ocean.platform'").fetchone()[0] == 2   # one per float
    assert world.refused() == []


def test_a_bad_answer_never_replaces_the_samples_and_the_day_is_read_again(world):
    Handler.days = {"2026-12-30": day(("2900001", "2026-12-30", 40.0, 5.0, 14.0))}
    world.run(2026, 12, 30)
    Handler.days["2026-12-31"] = HTML
    world.run(2026, 12, 31)
    assert world.rows()["2900001"][5] == 14.0 and world.refused() == ["argo.ifremer"]
    Handler.days["2026-12-31"] = day(("2900001", "2026-12-31", 40.0, 5.0, 14.5))
    world.run(2027, 1, 1)
    assert world.rows()["2900001"][5] == 14.5 and world.refused() == []
