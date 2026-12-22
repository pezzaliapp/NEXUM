"""PRODUCTION CHECK (2026-12-22): one insight less (exposure_context 195 → 194) stopped every publish from 2026-12-01.
A derived type may go down within a small tolerance; a type delivered by a source never; a collapse still stops."""

import json

import pytest

from tests.test_firms import pipe


@pytest.fixture
def check(tmp_path, monkeypatch):
    def go(prod, cand, versions=(10, 11)):
        def get(url):
            if url.endswith("/current.json"):
                return {"version": "p", "base": "/s/p/", "world_version": versions[0]}
            return {"data": {"by_type": prod}}
        monkeypatch.setattr(pipe, "_get_json", get)
        api = tmp_path / "s" / "c" / "api"
        api.mkdir(parents=True, exist_ok=True)
        (tmp_path / "current.json").write_text(json.dumps({"version": "c", "world_version": versions[1]}))
        (api / "status.json").write_text(json.dumps({"data": {"by_type": cand}}))
        return pipe.production_check("https://example.test", tmp_path)
    return go


def test_derived_types_are_the_rules():
    assert pipe.derived_types() == {"exposure_context", "event_event_association", "composite_context"}


def test_the_drop_of_december_is_published_and_said(check):
    r = check({"exposure_context": 195, "seismic.earthquake": 100}, {"exposure_context": 194, "seismic.earthquake": 120})
    assert r["fewer"] == {} and r["derived_fewer"] == {"exposure_context": [195, 194]}


@pytest.mark.parametrize("n,ok", [(186, True), (185, False), (0, False)])      # 5% of 195 = 9
def test_a_larger_drop_of_a_derived_type_stops(check, n, ok):
    if ok:
        check({"exposure_context": 195}, {"exposure_context": n})
    else:
        with pytest.raises(pipe.Stop) as e:
            check({"exposure_context": 195}, {"exposure_context": n})
        assert e.value.code == 8


def test_a_small_derived_type_never_disappears(check):
    with pytest.raises(pipe.Stop):
        check({"composite_context": 3}, {})


def test_a_source_type_never_goes_down(check):
    with pytest.raises(pipe.Stop) as e:
        check({"seismic.earthquake": 100, "exposure_context": 195}, {"seismic.earthquake": 99, "exposure_context": 194})
    assert "seismic.earthquake" in str(e.value) and "exposure_context" not in str(e.value)


def test_the_world_never_goes_back(check):
    with pytest.raises(pipe.Stop):
        check({"exposure_context": 1}, {"exposure_context": 1}, versions=(11, 10))
