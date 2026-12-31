"""WHAT CHANGED LATELY (2026-12-31): GET /recent-changes, from the Core's change log, claims and statuses. On the same
loopback world as test_usgs_verify — never a real source."""

import json
import types

from connectors import registers
from nexum.api import server as api
from nexum.api.server import Service
from nexum.core.query import Query
from tests.test_usgs_verify import DAY, NOW, PT1, REAL, USV, Handler, coll, deleted, feature, server, world  # noqa: F401

H = 3_600_000


def recent(w, days="1"):
    d = api.recent_changes_of(Query(w.nx.conn, w.nx.sources))["data"]
    return d["windows"][days]


def labels(x):
    return [i["label"] for i in x["items"]]


def rev(f, **p):
    g = json.loads(json.dumps(f))
    g["properties"].update(p)
    return g


def later(w, hours):
    w.nx.clock.t += hours * 3600


def test_empty_world(world):
    d = api.recent_changes_of(Query(world.nx.conn, world.nx.sources))["data"]
    assert d == {"end_ms": None, "windows": {}}


def test_new_late_updated_withdrawn(world):
    old = feature("us6000old1", NOW - 60 * DAY, 6.0, 10, 10, place="Old")
    Handler.feed = coll(PT1, REAL, USV, old)
    world.run()
    x = recent(world)
    assert x["new"]["n"] == 3 and x["new"]["late"] == 1 and x["new"]["types"] == [("seismic.earthquake", 3)]
    assert labels(x["new"])[0].startswith("M 7.0") and x["new"]["items"][0]["head"] == [["M", 7.0, "", 1]]    # the strongest first
    assert x["updated"]["n"] == x["withdrawn"]["n"] == 0

    # two days later: one magnitude corrected, one below the digit shown, one deleted, one new
    later(world, 48)
    t = REAL["properties"]["updated"] + 3 * DAY
    Handler.feed = coll(rev(REAL, mag=6.7, updated=t, title="M 6.7 - x"), rev(USV, mag=6.31, updated=t + DAY), feature("us6000new1", NOW + DAY, 5.0, 1, 1, place="New"))
    Handler.events = {"pt26297050": deleted(PT1)}
    world.run()
    x = recent(world)
    assert labels(x["new"]) == ["M 5.0 - New"] and x["new"]["late"] == 0
    assert x["updated"]["n"] == 1 and x["updated"]["items"][0]["change"] == [["M", 6.5, "", 1], ["M", 6.7, "", 1]]
    assert x["withdrawn"]["n"] == 1 and "cancellato dalla fonte" in labels(x["withdrawn"])[0]
    # over 7 days REAL, first received in them, is new with its present value, not updated
    y = recent(world, "7")
    assert y["new"]["n"] == 3 and y["new"]["late"] == 1 and y["updated"]["n"] == 0 and y["withdrawn"]["n"] == 1

    # a day and more without changes: the 24 hours are empty, although data were received
    later(world, 30)
    Handler.feed = coll(rev(REAL, mag=6.7, updated=t, title="M 6.7 - x"), rev(REAL, mag=6.7, updated=t, title="M 6.7 - x"))
    world.run()
    x = recent(world)
    assert (x["new"]["n"], x["updated"]["n"], x["withdrawn"]["n"]) == (0, 0, 0)


def test_a_value_changed_and_changed_back_is_not_a_change(world):
    Handler.feed = coll(REAL)
    world.run()
    later(world, 48)
    u = REAL["properties"]["updated"]
    Handler.feed = coll(rev(REAL, mag=6.9, updated=u + DAY))
    world.run()
    assert recent(world)["updated"]["items"][0]["change"][1][1] == 6.9
    Handler.feed = coll(rev(REAL, mag=6.5, updated=u + 2 * DAY))
    world.run()
    assert recent(world)["updated"]["n"] == 0


def test_the_rows_a_register_gained():
    end = 1_798_700_000_000                                   # 2026-12-31
    rows = [["A", "2026-12-31"], ["B", "2026-12-30"], ["C", "2026-12-25"], ["D", "2026-12-01"], ["E", None]]
    src = types.SimpleNamespace(id="s", options={"published_table": "t", "dated_field": "added"})
    svc = types.SimpleNamespace(sources={"s": src, "o": types.SimpleNamespace(id="o", options={"published_table": "u"})},
                                published_table=lambda n: {"data": {"fields": ["id", "added"], "rows": rows, "attribution": "x"}})
    [t] = Service.dated_rows(svc, end)
    assert t["windows"]["1"] == {"since": "2026-12-30", "n": 2, "rows": rows[:2]}
    assert t["windows"]["7"]["n"] == 3 and Service.dated_rows(svc, None) == []
    svc.published_table = lambda n: {"data": {"fields": [], "rows": [], "attribution": "x"}}
    assert Service.dated_rows(svc, end) == []
    kev = json.dumps({"vulnerabilities": [{"cveID": "CVE-1", "dateAdded": "2026-12-30"}]}).encode()
    assert "added" in registers.table([("k", kev, 1, "u")])["fields"]           # the field the registry names exists
