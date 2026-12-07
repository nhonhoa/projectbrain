"""Run pbrain with whichever installation this machine has.

Installed by `pbrain init` as `.claude/hooks/pbrain_run.py` and `.agents/hooks/pbrain_run.py`. Used
by agent hooks and the git pre-commit hook: `python <runner> <pbrain arguments>`.

Where pbrain is looked for, in order: the interpreter named by PBRAIN_PYTHON, the project's own
virtualenv (venv, .venv, env), the Python running this file, then a `pbrain` command on PATH (what
`uv tool install` and `pipx install` provide).

Fails open: when pbrain cannot be found or crashes, it exits 0. For an Antigravity (agy) hook it
also prints the reply that lets the agent go on, because agy treats a pre-tool hook without a
decision as a refusal.
"""

import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def commands():
    """Candidate command prefixes that run pbrain, best first."""
    pythons = []
    override = os.environ.get("PBRAIN_PYTHON")
    if override:
        pythons.append(override)
    for folder in ("venv", ".venv", "env"):
        for tail in (("Scripts", "python.exe"), ("bin", "python")):
            pythons.append(os.path.join(ROOT, folder, *tail))
    pythons.append(sys.executable)
    for python in pythons:
        if not os.path.isfile(python):
            continue
        try:
            probe = subprocess.run([python, "-c", "import pbrain"], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            yield [python, "-m", "pbrain"]
    tool = shutil.which("pbrain")
    if tool:
        yield [tool]


def agy_reply(args, payload):
    """What to print for an agy hook when pbrain gave no answer; None for anything else."""
    if len(args) < 2 or args[0] != "hook" or not isinstance(payload, dict):
        return None
    if not any(key in payload for key in ("hookEventName", "toolCall", "conversationId")):
        return None
    return {"decision": "allow"} if args[1] == "pre-tool-use" else {}


def main():
    args = sys.argv[1:]
    if not args or args[0] != "hook":
        for command in commands():
            return subprocess.run([*command, "--root", ROOT, *args]).returncode
        return 0
    data = sys.stdin.buffer.read()
    try:
        payload = json.loads(data.decode("utf-8", errors="replace") or "{}")
    except ValueError:
        payload = None
    out = b""
    code = 0
    for command in commands():
        try:
            done = subprocess.run(
                [*command, "--root", ROOT, *args], input=data, capture_output=True
            )
        except OSError:
            continue
        out, code = done.stdout, done.returncode
        sys.stderr.buffer.write(done.stderr)
        break
    reply = agy_reply(args, payload)
    if not out.strip() and reply is not None:
        out, code = (json.dumps(reply) + "\n").encode(), 0
    sys.stdout.buffer.write(out)
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    try:
        code = main()
    except Exception:  # noqa: BLE001 - never block work because the runner itself failed
        code = 0
    sys.exit(code)
