import textwrap
from pathlib import Path

import pytest

from skillkit import config


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path):
    """A repository with one skill for claude (link) and agy (copy), installing under tmp."""
    root = tmp_path / "repo"
    home = tmp_path / "home"
    write(
        root / "skillkit.toml",
        f"""
        skills_dir = "skills"
        backup_dir = '{(home / "backup").as_posix()}'
        [agents.claude]
        install_dir = '{(home / "claude").as_posix()}'
        [agents.codex]
        install_dir = '{(home / "codex-skills").as_posix()}'
        home = '{(home / "codex").as_posix()}'
        [agents.agy]
        install_dir = '{(home / "agy").as_posix()}'
        """,
    )
    write(
        root / "skills/demo/src/skill.toml",
        """
        name = "demo"
        version = "1.2.3"
        agents = ["claude", "agy"]
        description = "Shared description, it's quoted."
        [description_by_agent]
        agy = "Agy description."
        [plugin]
        description = "Plugin text."
        license = "MIT"
        """,
    )
    write(
        root / "skills/demo/src/SKILL.md",
        """
        # Demo

        Shared line.
        <!-- agent: claude -->
        Claude only.
        <!-- /agent -->
        <!-- agent: agy -->
        Agy only.
        <!-- /agent -->
        Call <!-- agent: claude -->`Agent`<!-- /agent --><!-- agent: agy -->`invoke_subagent`<!-- /agent -->.
        <!-- agent: claude, agy -->
        Both.
        <!-- /agent -->
        End.
        """,
    )
    write(
        root / "skills/demo/src/references/notes.md",
        "Notes <!-- agent: agy -->for agy<!-- /agent -->\n",
    )
    write(root / "skills/demo/src/agy/scripts/run.txt", "agy script\n")
    return config.load(root)
