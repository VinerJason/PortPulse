"""PortPulse - local multi-project process & port manager.

Layering
--------
``portpulse.models``  pure data models (dataclasses, no I/O)
``portpulse.core``    process/port engines, JSON persistence & runtime snapshots
``portpulse.ui``      PySide6 desktop shell (Phase 2/3)
"""

from __future__ import annotations

__all__ = ["APP_NAME", "__version__"]

APP_NAME = "PortPulse"
__version__ = "0.1.0"
