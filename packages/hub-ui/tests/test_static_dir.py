"""``hub_ui.static_dir()`` must work in an app without Django installed."""

import subprocess
import sys

SCRIPT = """
import sys
sys.modules['django'] = None   # any `import django...` now raises ImportError
import hub_ui
from pathlib import Path
d = Path(hub_ui.static_dir())
assert d.is_absolute() and d.is_dir(), d
assert (d / 'hub-grid.js').is_file() and (d / 'hub-grid.css').is_file() and (d / 'hub-ui.js').is_file()
import hub_ui.formatting   # the number formatter is Django-free too
print(hub_ui.__version__)
"""


def test_static_dir_without_django():
    proc = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "1.0.0"
