"""HubLazyRows under node + jsdom (stub IntersectionObserver, see run_lazy.js)."""

import json
import pathlib
import shutil
import subprocess

import pytest
from test_grid_js import _node_env

HERE = pathlib.Path(__file__).parent
STATIC = HERE.parent / "hub_ui" / "static" / "hub_ui"


@pytest.fixture(scope="module")
def js():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_lazy.js"), str(STATIC / "hub-ui.js")],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_watches_the_row_15_from_the_end_not_the_last(js):
    assert js["first"]["targets"] == ["r25"] and js["first"]["margin"] == "600px 0px"


def test_scrolling_box_is_the_root_when_it_really_scrolls(js):
    assert js["first"]["rootIsBox"] is True


def test_load_fires_only_when_the_row_is_reached(js):
    assert js["notYet"] == 0 and js["fired"] == 1


def test_observe_again_replaces_the_old_observer(js):
    assert js["reobserved"] == {"oldGone": True, "count": 2}


def test_nothing_observed_without_more_rows(js):
    assert js["noMore"]["count"] == 2 and js["noMore"]["gone"] is True


def test_short_list_watches_the_first_row_and_viewport_is_root(js):
    assert js["clamped"] == {"target": "r0", "rootIsNull": True}


def test_scroller_may_be_a_descendant_of_the_list(js):
    assert js["descendantRoot"] is True
