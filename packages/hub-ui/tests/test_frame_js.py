"""HubFrame under node + jsdom: iframes show a loading background until they load (see run_frame.js)."""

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
        ["node", str(HERE / "run_frame.js"), str(STATIC / "hub-ui.js")],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def waiting(state):
    return "data:image/svg+xml" in state["image"] and "hub-frame" in state["image"]


def test_inserted_iframe_gets_the_spinner_in_place(js):
    s = js["inserted"]
    assert waiting(s) and s["repeat"] == "no-repeat" and "center" in s["position"]
    assert (s["width"], s["height"]) == ("320px", "200px")
    assert s["src"] == "http://localhost/doc" and js["sameNode"]


def test_load_with_a_document_removes_it(js):
    s = js["loaded"]
    assert (s["image"], s["repeat"], s["position"]) == ("", "", "")
    assert (s["width"], s["height"]) == ("320px", "200px")
    assert js["srcdocLoaded"]["image"] == ""


def test_load_without_a_document_keeps_it(js):
    assert waiting(js["noSrc"]) and waiting(js["blank"])
    assert js["noSrcThenSrc"]["image"] == ""


def test_opt_out_and_own_background_are_untouched(js):
    assert js["off"]["image"] == ""
    assert "own.png" in js["own"]["image"] and "own.png" in js["ownLoaded"]["image"]
    assert js["own"]["repeat"] == ""
    assert js["restored"]["image"] == "" and js["restored"]["repeat"] == "repeat-x"


def test_nested_and_copied_iframes(js):
    assert waiting(js["inner"]) and waiting(js["cloned"])
    assert js["copyLoaded"]["image"] == ""


def test_iframes_parsed_after_the_script_in_head(js):
    assert waiting(js["parsed"])
    assert js["parsedLoaded"]["image"] == ""


def test_iframes_above_a_script_at_the_end_of_body(js):
    assert all(waiting(s) for s in js["earlyBefore"])
    # their load may have fired unheard; window load settles those that have a document and are not lazy
    document, bare, lazy = js["earlyAfter"]
    assert document["image"] == ""
    assert waiting(bare) and waiting(lazy)


def test_loaded_document_gets_no_permanent_spinner(js):
    assert js["readyState"] == "complete"
    assert [s["image"] for s in js["existing"]] == ["", ""]
