"""dev_bootstrap — Developer platform shared library package.

Exposes core modules for secrets/diceware, site profiles, and workstation automation.
"""

from __future__ import annotations

from . import secret, site_profile

__all__ = ["secret", "site_profile"]
__version__ = "0.2.0"
