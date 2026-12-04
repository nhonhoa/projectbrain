import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pbrain import __version__, cli

SRC = str(Path(__file__).resolve().parent.parent / "src")
RUNNER = Path(__file__).resolve().parent.parent / "src/pbrain/templates/pbrain_run.py"


def pbrain_env(**extra):
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra)
    return env


def test_version(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main(["--version"])
    assert info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_missing_subcommand_is_an_argparse_error(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2
    assert "required" in capsys.readouterr().err


def test_unknown_subcommand_is_an_argparse_error():
    with pytest.raises(SystemExit) as info:
        cli.main(["nope"])
    assert info.value.code == 2


def test_root_option_selects_another_project(tmp_path, project, run_cli, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out, _ = run_cli("--root", project, "wiki", "lint")
    assert code == 0
    assert "1 pages" in out


def test_root_option_without_config_uses_given_directory(tmp_path, run_cli):
    code, out, _ = run_cli("--root", tmp_path, "init")
    assert code == 0
    assert f"Project root: {tmp_path.resolve()}" in out


def test_module_help_in_subprocess():
    done = subprocess.run(
        [sys.executable, "-m", "pbrain", "--help"],
        capture_output=True,
        encoding="utf-8",
        env=pbrain_env(),
    )
    assert done.returncode == 0
    for command in ("init", "wiki", "check", "hook", "reuse", "sync", "cases"):
        assert command in done.stdout


def test_module_exit_code_propagates(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    helpers.write(tmp_path, "docs/wiki/index.md", "- [x](missing.md) - gone\n")
    done = subprocess.run(
        [sys.executable, "-m", "pbrain", "--root", str(tmp_path), "wiki", "lint"],
        capture_output=True,
        encoding="utf-8",
        env=pbrain_env(),
    )
    assert done.returncode == 1


def test_runner_runs_pbrain_from_a_project(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    runner = helpers.write(tmp_path, ".claude/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    done = subprocess.run(
        [sys.executable, str(runner), "--version"],
        capture_output=True,
        encoding="utf-8",
        env=pbrain_env(PBRAIN_PYTHON=sys.executable),
    )
    assert done.returncode == 0
    assert __version__ in done.stdout


def test_runner_propagates_failure_exit_code(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    helpers.write(tmp_path, "docs/wiki/index.md", "- [x](missing.md) - gone\n")
    runner = helpers.write(tmp_path, ".claude/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    done = subprocess.run(
        [sys.executable, str(runner), "wiki", "lint"],
        capture_output=True,
        encoding="utf-8",
        env=pbrain_env(PBRAIN_PYTHON=sys.executable),
    )
    assert done.returncode == 1


def test_runner_exits_zero_when_no_interpreter_has_pbrain(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    runner = helpers.write(tmp_path, ".claude/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    # -I (isolated) ignores PYTHONPATH and user site, and PATH is empty, so no pbrain is reachable.
    done = subprocess.run(
        [sys.executable, "-I", str(runner), "--version"],
        capture_output=True,
        encoding="utf-8",
        env=_isolated_env(tmp_path),
    )
    assert done.returncode == 0
    assert done.stdout == ""


def _isolated_env(tmp_path, path_dirs=()):
    """Environment where no interpreter can import pbrain and PATH holds only ``path_dirs``."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PBRAIN_PYTHON"] = str(tmp_path / "does-not-exist")
    env["PATH"] = os.pathsep.join(str(d) for d in path_dirs)
    probe = subprocess.run(
        [sys.executable, "-I", "-c", "import pbrain"], capture_output=True, env=env
    )
    if probe.returncode == 0:
        pytest.skip("pbrain is installed in this interpreter, cannot simulate its absence")
    return env


def test_runner_falls_back_to_pbrain_on_path(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    runner = helpers.write(tmp_path, ".agents/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    tools = tmp_path / "tools"
    if os.name == "nt":
        helpers.write(tools, "pbrain.cmd", "@echo from-path %*\r\n")
    else:
        fake = helpers.write(tools, "pbrain", '#!/bin/sh\necho from-path "$@"\n')
        fake.chmod(0o755)
    done = subprocess.run(
        [sys.executable, "-I", str(runner), "--version"],
        capture_output=True,
        encoding="utf-8",
        env=_isolated_env(tmp_path, [tools]),
    )
    assert done.returncode == 0
    assert "from-path" in done.stdout and "--version" in done.stdout


@pytest.mark.parametrize(
    ("event", "payload", "expected"),
    [
        ("pre-tool-use", {"hookEventName": "PreToolUse", "toolCall": {}}, {"decision": "allow"}),
        ("post-tool-use", {"hookEventName": "PostToolUse", "toolCall": {}}, {}),
        ("pre-tool-use", {"tool_name": "Write", "tool_input": {}}, None),  # Claude Code
    ],
)
def test_runner_without_pbrain_lets_agy_go_on(tmp_path, helpers, event, payload, expected):
    helpers.write(tmp_path, "pbrain.toml", "")
    runner = helpers.write(tmp_path, ".agents/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    done = subprocess.run(
        [sys.executable, "-I", str(runner), "hook", event],
        input=json.dumps(payload),
        capture_output=True,
        encoding="utf-8",
        env=_isolated_env(tmp_path),
    )
    assert done.returncode == 0
    assert (json.loads(done.stdout) if done.stdout.strip() else None) == expected


def test_runner_passes_hook_payload_to_pbrain(tmp_path, helpers):
    helpers.write(tmp_path, "pbrain.toml", "")
    runner = helpers.write(tmp_path, ".agents/hooks/pbrain_run.py", RUNNER.read_text("utf-8"))
    payload = {"hookEventName": "PreToolUse", "toolCall": {"name": "write_file", "args": {}}}
    done = subprocess.run(
        [sys.executable, str(runner), "hook", "pre-tool-use"],
        input=json.dumps(payload),
        capture_output=True,
        encoding="utf-8",
        env=pbrain_env(PBRAIN_PYTHON=sys.executable),
    )
    assert done.returncode == 0
    assert json.loads(done.stdout) == {"decision": "allow"}


def test_invalid_config_reports_error(tmp_path, run_cli):
    (tmp_path / "pbrain.toml").write_text("project = \n", encoding="utf-8")
    code, _, err = run_cli("--root", tmp_path, "check")
    assert code == 2
    assert "pbrain.toml" in err


def test_invalid_config_fails_open_for_hooks(tmp_path, run_cli, stdin):
    (tmp_path / "pbrain.toml").write_text("project = \n", encoding="utf-8")
    stdin("{}")
    code, out, _ = run_cli("--root", tmp_path, "hook", "stop")
    assert (code, out) == (0, "")


def _fake_venv(root):
    python = root / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    return python


@pytest.fixture
def reexec_calls(monkeypatch):
    """Record subprocess runs made by the re-exec; the probe for pbrain is made to succeed."""
    from pbrain import pyenv

    calls = []
    real_run = subprocess.run

    def fake_run(command, **kwargs):
        if command[1:3] != ["-m", "pbrain"]:
            return real_run(command, **kwargs)  # e.g. git calls made while loading the config
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.delenv("PBRAIN_PYTHON", raising=False)
    monkeypatch.delenv(pyenv.GUARD_ENV, raising=False)
    monkeypatch.delenv("PBRAIN_NO_REEXEC", raising=False)
    monkeypatch.setattr(pyenv, "has_pbrain", lambda python: True)
    monkeypatch.setattr(pyenv, "is_running", lambda python: False)
    monkeypatch.setattr(pyenv.subprocess, "run", fake_run)
    return calls


def test_check_reruns_under_the_project_venv(tmp_path, run_cli, reexec_calls):
    python = _fake_venv(tmp_path)
    code, _, _ = run_cli("--root", tmp_path, "check")
    assert code == 7
    command, kwargs = reexec_calls[0]
    assert command == [str(python), "-m", "pbrain", "--root", str(tmp_path), "check"]
    assert kwargs["env"]["PBRAIN_REEXEC"] == "1"
    assert "stdout" not in kwargs  # streams are inherited


def test_pbrain_python_wins_over_the_venv(tmp_path, run_cli, reexec_calls, monkeypatch):
    _fake_venv(tmp_path)
    other = tmp_path / "other-python"
    other.write_text("", encoding="utf-8")
    monkeypatch.setenv("PBRAIN_PYTHON", str(other))
    run_cli("--root", tmp_path, "cases", "check")
    assert reexec_calls[0][0][0] == str(other)


@pytest.mark.parametrize("guard", ["PBRAIN_REEXEC", "PBRAIN_NO_REEXEC"])
def test_no_rerun_when_opted_out(tmp_path, run_cli, reexec_calls, monkeypatch, guard):
    _fake_venv(tmp_path)
    monkeypatch.setenv(guard, "1")
    run_cli("--root", tmp_path, "check")
    assert reexec_calls == []


def test_no_rerun_when_already_in_that_venv(tmp_path, run_cli, reexec_calls, monkeypatch):
    from pbrain import pyenv

    _fake_venv(tmp_path)
    monkeypatch.setattr(pyenv, "is_running", lambda python: True)
    run_cli("--root", tmp_path, "check")
    assert reexec_calls == []


def test_no_rerun_for_machine_wide_commands(tmp_path, run_cli, reexec_calls):
    _fake_venv(tmp_path)
    run_cli("--root", tmp_path, "projects")
    assert reexec_calls == []


def test_no_rerun_when_the_venv_has_no_pbrain(tmp_path, run_cli, reexec_calls, monkeypatch):
    from pbrain import pyenv

    _fake_venv(tmp_path)
    monkeypatch.setattr(pyenv, "has_pbrain", lambda python: False)
    run_cli("--root", tmp_path, "check")
    assert reexec_calls == []


def test_is_running_detects_the_current_environment(tmp_path):
    from pathlib import Path

    from pbrain import pyenv

    assert pyenv.is_running(Path(sys.executable))
    assert not pyenv.is_running(_fake_venv(tmp_path))
