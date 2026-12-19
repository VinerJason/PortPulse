"""No-console launcher for PortPulse.

Double-click this file (Windows opens ``.pyw`` with ``pythonw.exe``) or run::

    pythonw portpulse.pyw

to start the app without a terminal window - which is what makes the system
tray icon the only visible surface when the main window is closed.
"""

from __future__ import annotations

import sys

if __name__ == "__main__":
    sys.exit(__import__("portpulse.app", fromlist=["main"]).main())
