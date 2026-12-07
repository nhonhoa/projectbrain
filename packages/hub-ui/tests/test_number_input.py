"""hub-ui.js under node + jsdom: shared parse cases, HubNumber inputs, table sort (see run_number.js)."""

import json
import pathlib
import shutil
import subprocess
from decimal import Decimal

import pytest
from test_grid_js import _node_env

from hub_ui.formatting import NUMBER_LOCALES

HERE = pathlib.Path(__file__).parent
STATIC = HERE.parent / "hub_ui" / "static" / "hub_ui"
CASES_FILE = HERE / "number_parse_cases.json"
CASES = {c["text"]: c for c in json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]}


@pytest.fixture(scope="module")
def js():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_number.js"), str(STATIC / "hub-ui.js"), str(STATIC / "hub-grid.js"),
         str(CASES_FILE)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_shared_cases(js):
    assert len(js["parse"]) == 3 * len(CASES)
    for got in js["parse"]:
        expected = CASES[got["text"]][got["locale"]]
        assert got["error"] == (expected == "ERR"), got
        value = None if expected in (None, "ERR") else float(Decimal(expected))
        assert got["value"] == value, got
        if "fmt" in got:
            assert got["fmt"] == value, got


def test_locale_tables_match(js):
    python = {k: v._asdict() for k, v in NUMBER_LOCALES.items()}
    assert js["locales"] == python
    assert js["marks"] == {k: v.decimal for k, v in NUMBER_LOCALES.items()}


def test_text_is_left_alone_while_typing_and_rewritten_on_commit(js):
    s = js["inputs"]
    assert s["dotDecimal"]["typing"]["value"] == "32.5"
    assert s["dotDecimal"]["after"]["value"] == "32,5" and s["dotDecimal"]["get"] == 32.5
    assert s["enter"]["after"]["value"] == "32,5"
    assert s["grouped"]["after"]["value"] == "1.234.567,5"
    assert s["integerOk"]["after"]["value"] == "1.234" and s["integerOk"]["get"] == 1234
    assert s["negative"]["after"]["value"] == "-1.234,5"
    assert s["big"]["after"]["value"] == "12.345.678.901.234.567.890,25"
    assert s["enUS"]["after"]["value"] == "1,234,567.5"
    assert s["empty"]["after"]["value"] == "" and s["empty"]["get"] is None and s["empty"]["formValid"]


@pytest.mark.parametrize("name,text,message", [
    ("malformed", "5k5", "Số không hợp lệ"),
    ("integerWithFraction", "32,5", "số nguyên"),
    ("tooManyPlaces", "1,239", "Tối đa 2"),
])
def test_wrong_input_keeps_text_and_blocks_the_form(js, name, text, message):
    s = js["inputs"][name]
    assert s["after"]["value"] == text and s["after"]["invalid"]
    assert message in s["after"]["message"]
    assert s["get"] is None and s["formValid"] is False
    assert not s["typing"]["invalid"]  # no red box until the person is done


def test_error_clears_and_commit_is_stable(js):
    s = js["inputs"]
    assert s["fixed"] == {"value": "1234", "invalid": False, "message": ""}
    assert s["idempotent"] == {"value": "1.234", "get": 1234}
    assert s["set"] == {"value": "12.345,5", "invalid": False, "message": "", "get": 12345.5}
    assert s["setNull"] == ""
    assert s["prefillBad"]["value"] == "12,5" and s["prefillBad"]["invalid"]
    assert s["prefillOk"] == {"value": "32.5", "invalid": False, "message": ""}


@pytest.mark.parametrize("name,text,value", [
    ("noLocale", "32,5", None), ("noLocaleEnter", "1.234", 1.234), ("unknownLocale", "5k5", None),
])
def test_without_a_locale_the_input_is_untouched(js, name, text, value):
    s = js["inputs"][name]
    assert s["after"] == {"value": text, "invalid": False, "message": ""}
    assert s["formValid"] and s["get"] == value


def test_set_without_a_locale_writes_a_machine_number(js):
    assert js["inputs"]["setNoLocale"] == {"value": "12345.5", "get": 12345.5}


def test_table_sort_of_cell_text(js):
    assert js["sort"]["none"] == ["300 ₫", "32.5", "1.250"]  # unchanged 1.3.1 reading
    assert js["sort"]["vi-VN"] == ["32.5", "300 ₫", "1.250"]
    assert js["sort"]["en-US"] == ["98.5", "300 USD", "1,250"]


def test_display_follows_the_declared_locale(js):
    vi = {"number": "1.234.567,50", "vnd": "1.234.567", "decimal": "1.234,5"}
    for key in ("none", "vi-VN"):
        assert {k: js["display"][key][k] for k in vi} == vi
        assert js["display"][key]["grid"] == [250000, 1.234, 32.5, 1234.5]
    en = js["display"]["en-US"]
    assert (en["number"], en["vnd"], en["decimal"]) == ("1,234,567.50", "1,234,567", "1,234.5")
    assert en["grid"][:3] == [250, 1234, 32.5]  # the marks swap roles on an en-US page
    assert js["display"]["none"]["locale"] is None and js["display"]["none"]["parse"] == 325  # as 1.3.1
    assert js["display"]["vi-VN"]["parse"] == 32.5
