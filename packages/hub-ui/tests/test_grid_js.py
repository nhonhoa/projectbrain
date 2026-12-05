"""HubGrid / HubDateRange under node + jsdom (skipped when node or jsdom is unavailable).

Each case lives in ``run_grid.js`` (a tiny harness that prints one JSON result per case).
jsdom is looked up through NODE_PATH, or a ``node_modules`` folder above the repository.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

HERE = pathlib.Path(__file__).parent
GRID_JS = HERE.parent / "hub_ui" / "static" / "hub_ui" / "hub-grid.js"


def _node_env():
    env = dict(os.environ)
    paths = [env.get("NODE_PATH", "")]
    for parent in HERE.resolve().parents:
        if (parent / "node_modules" / "jsdom").is_dir():
            paths.append(str(parent / "node_modules"))
            break
    env["NODE_PATH"] = os.pathsep.join(p for p in paths if p)
    return env


def _run():
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    env = _node_env()
    probe = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, env=env, timeout=60)
    if probe.returncode != 0:
        pytest.skip("jsdom not available")
    proc = subprocess.run(
        ["node", str(HERE / "run_grid.js"), str(GRID_JS)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def results():
    return {r["name"]: r for r in _run()}


def _names():
    text = (HERE / "run_grid.js").read_text(encoding="utf-8")
    return re.findall(r'^test\("([^"]+)"', text, re.M)


@pytest.mark.parametrize("name", _names())
def test_grid_case(results, name):
    assert name in results, "case did not run"
    assert results[name]["ok"], results[name].get("err")
