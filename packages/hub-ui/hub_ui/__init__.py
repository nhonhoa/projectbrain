"""Shared admin UI layer (JS modules, CSS, Django template components, number formatting).

Importing this package never imports Django: ``static_dir()`` works in any Python web app.
"""

import os

__version__ = "2.1.0"


def static_dir() -> str:
    """Absolute path of the folder holding the package JS/CSS (``hub-ui.js``, ``hub-grid.js``...).

    Mount it as static files in a non-Django app, e.g. FastAPI:
    ``app.mount("/hub-ui/static", StaticFiles(directory=hub_ui.static_dir()))``.
    """
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "hub_ui")
