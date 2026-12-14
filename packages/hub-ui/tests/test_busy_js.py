"""HubBusy and the UIDialog `action` option under node + jsdom (see run_busy.js)."""

import json
import pathlib
import shutil
import subprocess

import pytest
from test_grid_js import _node_env

HERE = pathlib.Path(__file__).parent
PKG = HERE.parent / "hub_ui"


@pytest.fixture(scope="module")
def js():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_busy.js"), str(PKG / "static" / "hub_ui" / "hub-ui.js"),
         str(PKG / "templates" / "hub_ui" / "ui_dialog.html")],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


IDLE = {"busy": None, "aria": None, "loading": False, "btnClass": False, "region": False}


def idle(state, disabled=False):
    return {k: state[k] for k in IDLE} == IDLE and state["disabled"] in (disabled, None)


def test_set_marks_a_button_and_restores_it(js):
    on = js["on"]
    assert (on["busy"], on["aria"], on["loading"], on["btnClass"], on["disabled"]) == (
        "button", "true", True, True, True)
    assert js["isBusy"] is True
    assert idle(js["off"])
    assert idle(js["preOff"], disabled=True)
    assert js["missing"] is None


def test_anchor_gets_aria_disabled_and_ignores_clicks(js):
    assert js["anchorOn"]["ariaDisabled"] == "true" and js["anchorOn"]["busy"] == "button"
    assert js["anchorBlocked"] == {"clicks": 0, "prevented": True}
    assert js["anchorOff"]["ariaDisabled"] == "false"
    assert js["anchorClicksAfter"] == 1


def test_region_and_button_with_its_own_spinner(js):
    assert js["regionOn"]["busy"] == "region" and js["regionOn"]["region"] and js["regionOn"]["loading"]
    assert idle(js["regionOff"])
    inner = js["innerOn"]
    assert inner["busy"] == "inner" and inner["loading"] and not inner["btnClass"] and inner["disabled"]


def test_during_runs_once_and_always_ends(js):
    assert js["duringOn"]["busy"] == "button"
    assert js["sameRun"] == {"runs": 1, "same": True}
    assert js["duringValue"] == 42 and idle(js["duringOff"])
    assert js["duringError"] == "boom" and idle(js["duringErrorOff"])
    assert js["syncError"] == "sync" and idle(js["syncErrorOff"])
    assert js["noElement"] == "plain"


def test_filter_bar_uses_it(js):
    on = js["filterOn"]
    assert on["busy"] == "inner" and on["aria"] == "true" and on["disabled"]
    assert idle(js["filterOff"])


def test_submit_keeps_the_submitter_value_then_waits(js):
    sync = js["submitSync"]
    assert idle(sync["s2"])                                 # not disabled while the form data is built
    assert ["act", "send"] in sync["data"] and ["q", "1"] in sync["data"]
    assert js["submitTick"]["s2"]["busy"] == "button" and idle(js["submitTick"]["s1"])
    assert idle(js["afterPageshow"])


def test_submit_only_when_opted_in_and_not_blocked(js):
    assert idle(js["notOpted"])
    assert idle(js["invalid"])
    assert idle(js["ownOther"]) and js["ownButton"]["busy"] == "button"
    assert idle(js["prevented"])
    assert js["timeoutOn"]["busy"] == "button" and idle(js["timeoutOff"])


def test_confirm_with_action_waits_for_the_server(js):
    assert js["actions"] is True
    working = js["dlgWorking"]
    assert working["ok"]["busy"] == "button" and working["cancelDisabled"] and working["shown"] == "flex"
    assert js["dlgEscIgnored"] == "flex"
    assert js["dlgResult"] is True
    after = js["dlgAfter"]
    assert idle(after["ok"]) and not after["cancelDisabled"] and after["shown"] == "none"


def test_confirm_action_error_rejects_and_closes(js):
    assert js["dlgError"] == "403"
    assert idle(js["dlgErrorAfter"]["ok"]) and js["dlgErrorAfter"]["shown"] == "none"
    assert js["dlgPlain"] is True


def test_prompt_action_gets_the_text_and_needs_it(js):
    assert js["promptEmpty"] == {"got": None, "shown": "flex", "busy": None}
    assert js["promptResult"] == "khách hủy" and js["promptGot"] == "khách hủy"


def test_dialog_opened_over_a_working_one(js):
    assert js["underResult"] is True and js["overStillShown"] == "flex"


def test_delete_button_and_dialog_wait_for_the_server(js):
    assert js["deleteWaiting"] == {"ok": "button", "button": "button", "row": True}
    assert js["deleteDone"] == {"row": False, "shown": "none"}
