"""Bundle the built agent skills into the wheel (see src/pbrain/agentskills.py).

The skills live once, in plugins/skills/<skill>/src, and skillkit commits a built copy per agent.
The wheel gets those built copies under pbrain/_bundled/<skill>/<agent>; nothing is duplicated in
git. A source checkout (editable install) reads plugins/skills directly.
"""

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent


class BuildPy(build_py):
    def run(self):
        super().run()
        # Every built skill; pbrain.agentskills.BUNDLED decides which ones `pbrain setup` installs.
        for source in sorted((ROOT / "plugins" / "skills").glob("*/*/skills/*")):
            skill, agent = source.name, source.parents[1].name
            if not (source / "SKILL.md").is_file():
                continue
            dest = Path(self.build_lib) / "pbrain" / "_bundled" / skill / agent
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))


setup(cmdclass={"build_py": BuildPy})
