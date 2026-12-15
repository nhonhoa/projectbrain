"""HubConfirm (htmx bridge, data-hub-confirm) and the Bootstrap-free UIDialog under node + jsdom."""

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
        ["node", str(HERE / "run_confirm.js"), str(PKG / "static" / "hub_ui" / "hub-ui.js"),
         str(PKG / "templates" / "hub_ui" / "ui_dialog.html")],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_htmx_confirm_ok_issues_the_request_and_waits(js):
    ask = js["htmxAsk"]
    assert ask["prevented"] and ask["shown"] == "flex" and ask["message"] == "Xóa bản ghi?"
    assert ask["okText"] == "Xóa" and "hub-dialog-btn--danger" in ask["okClass"] and ask["focusCancel"]
    assert js["htmxOk"] == {"calls": [True], "busy": "button", "shown": "none"}
    assert js["htmxAfter"]["busy"] is None


def test_htmx_confirm_cancel_does_not_issue(js):
    assert js["htmxCancel"] == {"calls": [], "busy": None}


def test_htmx_without_question_or_dialog_is_left_alone(js):
    assert js["htmxNoQuestion"] == {"prevented": False, "shown": "none", "calls": []}
    assert js["htmxUndefined"] == {"prevented": False, "shown": "none"}
    assert js["htmxNoDialog"] == {"prevented": False}


def test_form_confirm_asks_before_any_submit_handler(js):
    ask = js["formAsk"]
    assert ask["seen"] == 0 and ask["shown"] == "flex" and ask["message"] == "Áp dụng?"
    assert ask["okText"] == "Áp dụng" and ask["s1Busy"] is None
    assert "hub-dialog-btn--danger" in ask["okClass"] or "hub-dialog-btn--primary" in ask["okClass"]


def test_form_confirm_ok_resubmits_with_the_submitter_value_once(js):
    ok = js["formOk"]
    assert ok["shown"] == "none" and len(ok["seen"]) == 1
    assert ["apply", "1"] in ok["seen"][0] and ["q", "1"] in ok["seen"][0]
    assert js["formAgain"] == {"shown": "flex", "seen": 1}     # asks again: the flag was one-shot


def test_form_confirm_cancel_blocks(js):
    assert js["formCancel"] == {"seen": 1, "shown": "none"}


def test_button_attribute_overrides_the_form(js):
    assert js["buttonWins"]["message"] == "Xóa hết?"
    assert ["apply", "del"] in js["buttonOk"]["last"]


def test_htmx_forms_and_plain_forms_are_not_touched(js):
    assert js["hxForm"] == {"seen": 1, "shown": "none"}
    assert js["plainForm"] == {"seen": 1, "shown": "none"}


def test_dialog_hides_input_and_detail_without_bootstrap(js):
    c = js["dlgConfirm"]
    assert c["input"] is True and c["detail"] is True and c["active"] == "ui-dialog-ok" and c["svg"]
    assert js["dlgPrompt"]["input"] is False and js["dlgPrompt"]["active"] == "ui-dialog-input"
    assert js["dlgDetail"]["detail"] is False and js["dlgDetail"]["cancelDisplay"] == "none"
    assert "hub-dialog-icon--success" in js["dlgDetail"]["icon"]
    assert js["bootstrapLeft"] is False


def test_danger_confirm_focuses_cancel_and_enter_follows_focus(js):
    assert js["dlgDanger"]["active"] == "ui-dialog-cancel"
    assert "hub-dialog-btn--danger" in js["dlgDanger"]["okClass"]
    assert js["enterOnCancel"] is False and js["enterOnOk"] is True and js["enterWarning"] is True


def test_toast_uses_hub_classes(js):
    assert js["toast"]["cls"].startswith("hub-toast hub-toast--danger") and js["toast"]["text"] == "Xong"


def test_dialog_goes_inside_an_open_modal_dialog(js):
    m = js["inModal"]
    assert m["parent"] == "m" and m["toastParent"] == "m"
    assert m["escPrevented"] is True and m["escReachedDialog"] is False and m["result"] is False
    assert js["noModalParent"] == "BODY"


def test_enter_in_prompt_input_does_not_leak_to_the_next_dialog(js):
    assert js["promptEnter"] == {"prevented": True, "value": "x"}
