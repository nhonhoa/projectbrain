"""hub-features: a box of shared Django features.

Layout: each feature is a sub-package that is its own Django app.

- ``hub_features.releases``: release gate (dev / pilot / public) for URLs and menus, management page,
  change log, usage stats. Add ``"hub_features.releases"`` to ``INSTALLED_APPS``.

Later features (quick feature search, SSO integration helpers, ...) get their own sub-package; this root
module holds only the version.
"""

__version__ = "0.1.0"
