"""``.gitignore`` guard for the generated ``.dev-runtime.json`` snapshot.

The project level snapshot is written into the workspace root so AI agents can
find it. If that workspace is a git repository with a ``.gitignore``, the rule
must be present - otherwise every agent run dirties the git status.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from portpulse.models.project import RUNTIME_FILENAME

__all__ = ["GitignoreStatus", "check_gitignore", "ensure_ignored"]

#: literal rule appended when auto-ignoring
IGNORE_RULE = RUNTIME_FILENAME


class GitignoreStatus(str, Enum):
    NO_GITIGNORE = "no_gitignore"          # nothing to do
    ALREADY_IGNORED = "already_ignored"    # rule already covers the file
    APPENDED = "appended"                  # rule appended by us
    NEEDS_CONFIRMATION = "needs_confirmation"  # rule missing, user must decide
    DISABLED = "disabled"                  # policy turned off


@dataclass(frozen=True)
class GitignoreCheck:
    status: GitignoreStatus
    gitignore_path: Path | None = None

    @property
    def needs_action(self) -> bool:
        return self.status is GitignoreStatus.NEEDS_CONFIRMATION


def _iter_rules(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    rules: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            continue  # negation rules never un-ignore our snapshot name
        rules.append(line.rstrip("/"))
    return rules


def _rule_matches(rule: str, filename: str) -> bool:
    """Approximate gitignore matching for a single root level file name."""
    candidate = rule.lstrip("/")
    if candidate.startswith("**/"):
        candidate = candidate[3:]
    if "/" not in candidate:
        # matches at any depth -> for a root level file, just match the name
        return fnmatch.fnmatch(filename, candidate)
    return fnmatch.fnmatch(filename, candidate)


def is_ignored(gitignore: Path, filename: str = RUNTIME_FILENAME) -> bool:
    return any(_rule_matches(rule, filename) for rule in _iter_rules(gitignore))


def check_gitignore(root_dir: str | Path, filename: str = RUNTIME_FILENAME) -> GitignoreCheck:
    """Inspect ``<root_dir>/.gitignore`` without mutating anything."""
    root = Path(root_dir)
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return GitignoreCheck(GitignoreStatus.NO_GITIGNORE, gitignore)
    if is_ignored(gitignore, filename):
        return GitignoreCheck(GitignoreStatus.ALREADY_IGNORED, gitignore)
    return GitignoreCheck(GitignoreStatus.NEEDS_CONFIRMATION, gitignore)


def append_ignore_rule(
    root_dir: str | Path,
    filename: str = RUNTIME_FILENAME,
    *,
    marker: str = "# PortPulse",
) -> bool:
    """Append the ignore rule to ``.gitignore`` (idempotent). Returns success."""
    root = Path(root_dir)
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return False
    if is_ignored(gitignore, filename):
        return True
    try:
        existing = gitignore.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    needs_newline = bool(existing) and not existing.endswith("\n")
    block = f"{marker}\n{filename}\n"
    payload = existing + ("\n" if needs_newline else "") + block
    from portpulse.core.atomic_io import atomic_write_text

    try:
        atomic_write_text(gitignore, payload)
    except Exception:
        return False
    return True


def ensure_ignored(
    root_dir: str | Path,
    mode: str = "prompt",
    filename: str = RUNTIME_FILENAME,
) -> GitignoreCheck:
    """Apply the configured gitignore policy.

    ``mode`` is one of ``"append"`` (write the rule automatically),
    ``"prompt"`` (report that the user must decide - UI shows a toast/confirm),
    or ``"off"``.
    """
    if mode not in {"append", "prompt", "off"}:
        raise ValueError(f"unknown gitignore mode: {mode!r}")
    if mode == "off":
        return GitignoreCheck(GitignoreStatus.DISABLED)
    check = check_gitignore(root_dir, filename)
    if check.status is GitignoreStatus.NEEDS_CONFIRMATION and mode == "append":
        if append_ignore_rule(root_dir, filename):
            return GitignoreCheck(GitignoreStatus.APPENDED, check.gitignore_path)
    return check
