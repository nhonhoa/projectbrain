"""The committed agent skills must match their single source (plugins/skills/*/src).

skillkit is a separate package (packages/skillkit); pbrain does not import it. This test only
keeps the repository honest: edit the source, then run `skillkit build`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_built_skills_match_their_source():
    sys.path.insert(0, str(ROOT / "packages" / "skillkit"))
    try:
        from skillkit import build, config
    finally:
        sys.path.pop(0)
    repo = config.load(ROOT)
    skills = build.discover(repo)
    assert skills, "no skill sources found"
    problems = [p for skill in skills for p in build.diff(repo, skill)]
    assert problems == [], "run `skillkit build`:\n" + "\n".join(problems)
