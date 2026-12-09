"""scripts/resync-rewritten-history.sh, run only on throwaway repos made under tmp_path.

The script is destructive (reflog expire, gc --prune=now, branch and tag deletion). Every run here
goes to a clone whose origin is a bare repo inside tmp_path; run_script() checks that before it
starts the script, and the script itself refuses an origin that does not match REMOTE_MATCH,
which is set to that bare repo's unique folder name.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "resync-rewritten-history.sh"


def find_bash():
    """Git Bash on Windows (never WSL's bash.exe), bash elsewhere."""
    if os.name == "nt":
        try:
            exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True,
                                       check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
        root = Path(exec_path).parents[2]  # <git>/mingw64/libexec/git-core
        for cand in (root / "bin" / "bash.exe", root / "usr" / "bin" / "bash.exe"):
            if cand.exists():
                return str(cand)
        return None
    return shutil.which("bash")


BASH = find_bash()


def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0")
    return env


def git(cwd, *args, check=True):
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                         env=clean_env())
    if check and res.returncode:
        raise AssertionError(f"git {' '.join(args)} failed in {cwd}:\n{res.stderr}")
    return res.stdout.strip()


def commit(cwd, name, text):
    (Path(cwd) / name).write_text(text, encoding="utf-8")
    git(cwd, "add", name)
    git(cwd, "commit", "-q", "-m", f"{name}: {text}")
    return git(cwd, "rev-parse", "HEAD")


def make_world(tmp):
    """Old history on a bare remote, a clone of it, then the remote rewritten under the clone."""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    remote = tmp / "sandbox-origin-resync.git"
    git(tmp, "init", "-q", "--bare", "-b", "main", str(remote))
    maint = tmp / "maint"
    git(tmp, "init", "-q", "-b", "main", str(maint))
    git(maint, "remote", "add", "origin", str(remote))
    base = commit(maint, "a.txt", "base")
    old_mark = commit(maint, "b.txt", "secret")
    old_tip = commit(maint, "c.txt", "more")
    git(maint, "tag", "v1")
    git(maint, "push", "-q", "origin", "main", "v1")
    clone = tmp / "clone"
    git(tmp, "clone", "-q", str(remote), str(clone))
    # The rewrite: same base, new commits without the secret, forced over main and v1.
    git(maint, "reset", "-q", "--hard", base)
    commit(maint, "b.txt", "clean")
    commit(maint, "c.txt", "more")
    git(maint, "tag", "-f", "v1")
    git(maint, "push", "-q", "-f", "origin", "main", "v1")
    return {"remote": remote, "clone": clone, "old_mark": old_mark, "old_tip": old_tip}


def run_script(world, script=SCRIPT, *args):
    clone, remote = world["clone"], world["remote"]
    url = git(clone, "remote", "get-url", "origin")
    # Never let the destructive script near a real clone or a real remote.
    assert Path(url).resolve() == remote.resolve(), url
    top = Path(git(clone, "rev-parse", "--show-toplevel")).resolve()
    assert remote.parent.resolve() in top.parents
    env = clean_env()
    env.update(OLD_MARK=world["old_mark"], OLD_TIP=world["old_tip"], REMOTE_MATCH=remote.name)
    return subprocess.run([BASH, str(script), *args], cwd=clone, capture_output=True, text=True,
                          env=env)


def backups(world):
    return sorted(world["clone"].parent.glob("clone-old-history-*"))


def bundle_has(world, sha):
    """Is the commit in the backup bundle (unbundled into a scratch repo)?"""
    found = backups(world)
    if not found:
        return False
    check = world["clone"].parent / "bundle-check"
    git(world["clone"].parent, "init", "-q", str(check))
    git(check, "fetch", "-q", str(found[-1] / "all.bundle"), "refs/*:refs/b/*", check=False)
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=check,
                          env=clean_env()).returncode == 0


# Each scenario changes the clone and returns the local-only commit to look for (or None).
def sc_clean(clone):
    return None


def sc_branch(clone):
    git(clone, "switch", "-q", "-c", "feat")
    return commit(clone, "f.txt", "feature")


def sc_detached(clone):
    git(clone, "switch", "-q", "--detach")
    return commit(clone, "d.txt", "detached")


def sc_tag(clone):
    git(clone, "switch", "-q", "--detach")
    sha = commit(clone, "t.txt", "tagged")
    git(clone, "tag", "mine")
    git(clone, "switch", "-q", "main")
    git(clone, "reflog", "expire", "--expire=now", "--all")  # only the tag holds it
    return sha


def sc_moved_tag(clone):
    """A local tag with a remote name, moved to a local commit."""
    git(clone, "switch", "-q", "--detach")
    sha = commit(clone, "t.txt", "moved tag")
    git(clone, "tag", "-f", "v1")
    git(clone, "switch", "-q", "main")
    git(clone, "reflog", "expire", "--expire=now", "--all")
    return sha


def sc_reflog_only(clone):
    sha = commit(clone, "r.txt", "dropped")
    git(clone, "reset", "-q", "--hard", "HEAD~1")
    return sha


def sc_stash(clone):
    (clone / "a.txt").write_text("stashed\n", encoding="utf-8")
    git(clone, "stash", "-q")
    return None


def sc_dirty(clone):
    (clone / "a.txt").write_text("dirty\n", encoding="utf-8")
    return None


def sc_custom_ref(clone):
    git(clone, "switch", "-q", "--detach")
    sha = commit(clone, "k.txt", "kept by a custom ref")
    git(clone, "update-ref", "refs/keep/x", sha)
    git(clone, "switch", "-q", "main")
    return sha


# name: (setup, local work expected, commit must survive in the repo after the run)
SCENARIOS = {
    "clean": (sc_clean, False, False),
    "branch": (sc_branch, True, True),
    "detached": (sc_detached, True, True),
    "local_tag": (sc_tag, True, True),
    "moved_tag": (sc_moved_tag, True, True),
    "reflog_only": (sc_reflog_only, True, True),
    "stash": (sc_stash, True, False),
    "dirty": (sc_dirty, True, False),
    "custom_ref": (sc_custom_ref, False, True),
}

needs_bash = pytest.mark.skipif(BASH is None, reason="needs bash and git")


@needs_bash
@pytest.mark.slow
@pytest.mark.parametrize("name", list(SCENARIOS))
def test_no_local_commit_is_lost(tmp_path, name):
    setup, local_work, survives = SCENARIOS[name]
    world = make_world(tmp_path)
    sha = setup(world["clone"])
    res = run_script(world)
    assert res.returncode == 0, res.stdout + res.stderr
    clone = world["clone"]
    assert git(clone, "rev-parse", "main") == git(clone, "rev-parse", "origin/main")
    if local_work:
        assert backups(world), res.stdout
    else:
        assert not backups(world), res.stdout
        purged = subprocess.run(["git", "cat-file", "-e", world["old_mark"]], cwd=clone,
                                env=clean_env()).returncode != 0
        if name == "custom_ref":
            # A ref the script leaves alone keeps the old history: it must say so.
            assert not purged and "refs/keep/x" in res.stdout, res.stdout
        else:
            assert purged
    if sha and survives:
        assert subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=clone,
                              env=clean_env()).returncode == 0
    if sha and local_work:
        assert bundle_has(world, sha)


@needs_bash
@pytest.mark.slow
def test_dry_run_reports_unbranched_commits(tmp_path):
    world = make_world(tmp_path)
    sc_detached(world["clone"])
    res = run_script(world, SCRIPT, "--dry-run")
    assert res.returncode == 0, res.stderr
    assert "Local commits outside the branches: 1" in res.stdout
    assert not backups(world)


@needs_bash
def test_script_parses():
    assert subprocess.run([BASH, "-n", str(SCRIPT)]).returncode == 0


if __name__ == "__main__":
    # Scenario table for a given script: python tests/test_resync_history_script.py <script> <dir>
    import tempfile
    script = Path(sys.argv[1]).resolve()
    base = Path(sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp())
    for name, (setup, _, _) in SCENARIOS.items():
        world = make_world(base / name)
        sha = setup(world["clone"])
        res = run_script(world, script)
        alive = sha and subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"],
                                       cwd=world["clone"], env=clean_env()).returncode == 0
        print(f"{name:12} exit={res.returncode} backup={'yes' if backups(world) else 'no':3} "
              f"commit={'n/a' if not sha else ('kept' if alive else 'LOST')} "
              f"in_bundle={'n/a' if not sha else bundle_has(world, sha)}")
