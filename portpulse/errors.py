"""Shared exception hierarchy for PortPulse."""

from __future__ import annotations

__all__ = [
    "PortPulseError",
    "ValidationError",
    "StorageError",
    "CorruptJsonError",
    "LaunchError",
    "ProcessControlError",
    "PortReleaseError",
]


class PortPulseError(Exception):
    """Base class for every PortPulse specific error."""


class ValidationError(PortPulseError):
    """Raised when a config/model object fails validation."""


class StorageError(PortPulseError):
    """Raised when a JSON store cannot be read or written."""


class CorruptJsonError(StorageError):
    """Raised when a JSON file exists but cannot be decoded."""


class LaunchError(PortPulseError):
    """Raised when a service command cannot be started."""


class ProcessControlError(PortPulseError):
    """Raised when a process tree cannot be terminated."""


class PortReleaseError(ProcessControlError):
    """Raised when a TCP port stays occupied past the release deadline."""
