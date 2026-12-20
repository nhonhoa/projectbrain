"""HubSelect under node + jsdom (skipped when node or jsdom is unavailable). Cases: ``run_select.js``."""

import json
import pathlib
import re
import shutil
import subprocess

import pytest
from test_grid_js import _node_env

HERE = pathlib.Path(__file__).parent
STATIC = HERE.parent / "hub_ui" / "static" / "hub_ui"


def _run():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode != 0:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_select.js"), str(STATIC / "hub-select.js"), str(STATIC / "hub-grid.js")],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def results():
    return {r["name"]: r for r in _run()}


def _names():
    text = (HERE / "run_select.js").read_text(encoding="utf-8")
    return re.findall(r'^test\("([^"]+)"', text, re.M)


@pytest.mark.parametrize("name", _names())
def test_select_case(results, name):
    assert name in results, "case did not run"
    assert results[name]["ok"], results[name].get("err")
