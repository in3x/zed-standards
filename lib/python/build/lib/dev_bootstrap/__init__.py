"""dev_bootstrap — Developer platform shared library package.

Exposes core modules for secrets/diceware, site profiles, and workstation automation.
"""

from __future__ import annotations

from . import archive, merge, migration, paths, schema, secret, security, site_profile

__version__ = "2.0"
__released__ = "2027-01-02"

__all__ = [
    "__released__",
    "__version__",
    "archive",
    "merge",
    "migration",
    "paths",
    "schema",
    "secret",
    "security",
    "site_profile",
]
