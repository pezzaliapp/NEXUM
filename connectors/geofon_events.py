"""GEOFON earthquake bulletin (GFZ Potsdam), FDSN event service, text format. CC BY 4.0, no key.

A SECOND, INDEPENDENT determination of the earthquakes NEXUM takes from USGS: only a table (table()), compared by the
browser with the earthquake on screen (ui/src/lib/secondsource.ts, limits in ui/src/config/secondsource.json). No record is stored.

Windows: every month from 2026 (M >= 4.3; NEXUM has USGS from M 4.5), every half year 2015-2025 (M >= 5.2; NEXUM has
USGS from M 5.5). An open month (ended less than 30 days ago) is asked at every run; a closed window once, at most
OLD_PER_RUN a run, the newest first (a half year takes the service about 15 s, measured 2026-12-30). A month is not
asked on its first day: with no event yet the service answers 204, which is no data.
"""

import csv
import datetime as dt
import io
import urllib.parse

from nexum.core.scheduler import FetchRequest

VERSION = "1.0.0"
URL = "https://geofon.gfz.de/fdsnws/event/1/query"
FIRST_YEAR, MONTHS_FROM = 2015, 2026
MIN_MAG_MONTH, MIN_MAG_HALF = 4.3, 5.2
OPEN_DAYS, OLD_PER_RUN = 30, 12
AGENCY = "GFZ"                      # another agency's solution would not be independent of it: never kept
NEEDED = ("EventID", "Time", "Latitude", "Longitude", "Depth/km", "Contributor", "MagType", "Magnitude")


def describe():
    return {"connector_version": VERSION, "produces": []}


def _windows(today):
    """(key, start, end, minimum magnitude), the newest first; the end is exclusive."""
    out = []
    y, m = today.year, today.month
    while y >= MONTHS_FROM:
        out.append((f"month:{y}-{m:02}", dt.date(y, m, 1), dt.date(y + m // 12, m % 12 + 1, 1), MIN_MAG_MONTH))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    for y in range(MONTHS_FROM - 1, FIRST_YEAR - 1, -1):
        out.append((f"half:{y}-2", dt.date(y, 7, 1), dt.date(y + 1, 1, 1), MIN_MAG_HALF))
        out.append((f"half:{y}-1", dt.date(y, 1, 1), dt.date(y, 7, 1), MIN_MAG_HALF))
    return out


def _closed(end, today):
    return end <= today - dt.timedelta(days=OPEN_DAYS)


def _utc_today():
    return dt.datetime.now(dt.timezone.utc).date()


def plan(mode, state, source, today=None):
    today = today or _utc_today()
    done, reqs, old = set(state.get("windows_done", [])), [], 0
    for key, start, end, mag in _windows(today):
        if key in done or start >= today:
            continue
        if _closed(end, today):
            old += 1
            if old > OLD_PER_RUN:
                break
        q = urllib.parse.urlencode({"format": "text", "starttime": start.isoformat(), "endtime": end.isoformat(),
                                    "minmagnitude": mag})
        reqs.append(FetchRequest(f"{URL}?{q}", key))
    return reqs


def page_info(data: bytes):
    return {"usable": usable(data)}


def next_state(state, request, result, today=None):
    today = today or _utc_today()
    st = dict(state)
    end = next((e for k, _s, e, _m in _windows(today) if k == request.resource_key), None)
    if end and _closed(end, today) and (result or {}).get("usable"):     # a closed window is asked until it is whole
        st["windows_done"] = sorted(set(st.get("windows_done", [])) | {request.resource_key})
    return st


def parse(data: bytes, meta: dict):
    return iter(())


def _rows(data: bytes) -> list:
    """The lines as dictionaries; [] when the payload is not the bulletin, whole."""
    try:
        lines = list(csv.reader(io.StringIO(data.decode("utf-8")), delimiter="|", quoting=csv.QUOTE_NONE))
    except (UnicodeDecodeError, csv.Error):
        return []
    lines = [r for r in lines if r]
    if not lines or not lines[0][0].startswith("#"):
        return []
    head = [c.strip().lstrip("#") for c in lines[0]]
    if not set(NEEDED) <= set(head) or any(len(r) != len(head) for r in lines[1:]):
        return []
    return [dict(zip(head, (c.strip() for c in r))) for r in lines[1:]]


def usable(data) -> bool:
    return bool(data) and bool(_rows(data))


def _ms(s: str) -> int:
    t = dt.datetime.fromisoformat(s.rstrip("Z"))
    return round(t.replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


def _f(x):
    try:
        return float(x)
    except ValueError:
        return None


def table(payloads):
    """rows: GEOFON's own earthquakes by time; notes.windows: what was asked and when ([from, to, min. magnitude, fetched],
    ms), so that an earthquake outside them is never said to be missing from GEOFON."""
    by_id, windows = {}, []
    for _key, data, fetched, url in sorted(payloads, key=lambda p: p[2]):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        windows.append([_ms(q["starttime"]), _ms(q["endtime"]), float(q["minmagnitude"]), fetched])
        for r in _rows(data):
            if r["Contributor"] != AGENCY or r.get("EventType", "") not in ("", "earthquake"):
                continue
            lat, lon = _f(r["Latitude"]), _f(r["Longitude"])
            try:
                t = _ms(r["Time"])
            except ValueError:
                continue
            if lat is None or lon is None:
                continue
            by_id[r["EventID"]] = [t, round(lat, 2), round(lon, 2), _f(r["Depth/km"]), _f(r["Magnitude"]), r["MagType"] or None, r["EventID"]]
    return {"fields": ["t_ms", "lat", "lon", "depth_km", "magnitude", "magnitude_type", "id"],
            "rows": sorted(by_id.values(), key=lambda r: (r[0], r[6])), "notes": {"windows": sorted(windows)}}
