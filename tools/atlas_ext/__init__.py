"""Atlas extension catalog validation and fail-closed installation helpers.

This package deliberately does not implement a UI or a general process manager.
A future Starter owns its own integration, child supervision, secrets, and prompts.
The narrow foreground runner and installer are explicit opt-in helpers, not Starter certification.
"""

__version__ = "1.1.0"
SCHEMA_VERSION = "1.1.0"
