"""embed-frame.js / embed-host.js under node + jsdom: modal messages and scrolling (see run_embed.js)."""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

HERE = pathlib.Path(__file__).parent
STATIC = HERE.parent / "hub_embed" / "static" / "hub_embed"


def _node_env():
    env = dict(os.environ)
    paths = [env.get("NODE_PATH", "")]
    for parent in HERE.resolve().parents:
        if (parent / "node_modules" / "jsdom").is_dir():
            paths.append(str(parent / "node_modules"))
            break
    env["NODE_PATH"] = os.pathsep.join(p for p in paths if p)
    return env


@pytest.fixture(scope="module")
def js():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_embed.js"), str(STATIC)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def msg(open_, top=None):
    m = {"type": "hub-embed:modal", "open": open_}
    if top is not None:
        m["top"] = top
    return m


def test_bootstrap_modal_is_detected_with_its_box_top(js):
    assert js["bsInitial"] == []
    assert js["bsOpen"] == [msg(True, 1200)]
    assert js["bsClosed"] == [msg(True, 1200), msg(False)]


def test_generic_dialog_and_hidden_aria_modal(js):
    assert js["hiddenAria"] == []
    assert js["dialogOpen"] == [msg(True, 0)]
    assert js["dialogClosed"] == [msg(True, 0), msg(False)]


def test_manual_api_and_detection_off(js):
    assert js["disabledDetect"] == []
    # a second open (new popup over the first) is sent again
    assert js["manual"] == [msg(True, 300), msg(True, 0), msg(False)]


def test_custom_selector(js):
    assert js["customSelector"] == [msg(True, 0)]


def test_host_scrolls_iframe_top_into_view_and_restores(js):
    assert js["hostOpenLog"] == [["intoView", {"block": "start"}]]
    assert js["hostOpenY"] == 100
    assert js["hostCloseLog"][-1] == ["scrollTo", 0, 1000]
    assert js["hostCloseY"] == 1000
    assert js["hostEvents"] == [["modal", {"open": True, "top": 0}], ["modal", {"open": False, "top": 0}]]


def test_host_scrolls_to_the_box_below_the_top(js):
    assert js["hostTopLog"] == [["intoView", {"block": "start"}], ["scrollBy", 0, 484]]


def test_host_leaves_a_visible_popup_alone(js):
    assert js["hostVisibleLog"] == []


def test_host_does_not_undo_the_users_scroll(js):
    assert js["hostUserScrolledLog"] == [["intoView", {"block": "start"}]]


def test_host_options_turn_scrolling_off(js):
    assert js["hostOffLog"] == []
    assert js["hostOffEvents"] == [["modal", {"open": True, "top": 0}]]
    assert js["hostNoRestoreLog"] == [["intoView", {"block": "start"}]]


def test_host_ignores_other_origins(js):
    assert js["hostWrongOriginLog"] == []
