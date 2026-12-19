"""Path and template validation shared by validation, installation, and lifecycle helpers."""

from __future__ import annotations

import os
import re
import stat
import tempfile
from pathlib import Path, PurePosixPath
from typing import Mapping

from .errors import fail

ROOT_NAMES = frozenset({"program", "data", "cache", "logs"})
_RESERVED_WINDOWS = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_TEMPLATE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_DRIVE = re.compile(r"^[A-Za-z]:")


def validate_relative_path(value: str, *, label: str = "path") -> str:
    """Validate a portable, relative manifest path (never a host absolute path)."""
    if not isinstance(value, str) or not value or len(value) > 512:
        fail("UNSAFE_PATH", f"{label} must be a non-empty string of at most 512 characters")
    if "\x00" in value or "\\" in value or value.startswith(("/", "~")) or _DRIVE.match(value):
        fail("UNSAFE_PATH", f"{label} contains an absolute, drive-qualified, or backslash path", path=value)
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        fail("UNSAFE_PATH", f"{label} contains an empty, current, or parent path segment", path=value)
    for part in parts:
        # Colons can create Windows alternate data streams. Trailing dots/spaces and
        # device names are rejected even on non-Windows hosts so packages are portable.
        upper = part.rstrip(" .").upper()
        if ":" in part or part != part.rstrip(" .") or upper in _RESERVED_WINDOWS:
            fail("UNSAFE_PATH", f"{label} contains a Windows-unsafe path segment", path=value, segment=part)
        if any(ord(char) < 32 for char in part):
            fail("UNSAFE_PATH", f"{label} contains a control character", path=value)
    return value


def validate_path_template(value: str, *, label: str = "path") -> str:
    """Allow only ${program}, ${data}, ${cache}, or ${logs} at the start of a path."""
    if not isinstance(value, str) or not value:
        fail("UNSAFE_PATH", f"{label} must be a path template")
    match = _TEMPLATE.match(value)
    if not match or match.group(1) not in ROOT_NAMES:
        fail("UNSAFE_PATH", f"{label} must start with an allowed app-managed root template", path=value)
    end = match.end()
    if end < len(value) and value[end] != "/":
        fail("UNSAFE_PATH", f"{label} has an invalid root template boundary", path=value)
    remainder = value[end:].lstrip("/")
    if remainder:
        validate_relative_path(remainder, label=label)
    if _TEMPLATE.search(value[end:]):
        fail("UNSAFE_PATH", f"{label} contains more than one path root template", path=value)
    return value


def render_string(value: str, roots: Mapping[str, Path], *, label: str = "value") -> str:
    """Render approved root placeholders without invoking a shell or expanding env vars."""
    if "\x00" in value:
        fail("UNSAFE_VALUE", f"{label} contains NUL")

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in ROOT_NAMES or name not in roots:
            fail("UNKNOWN_TEMPLATE", f"{label} uses unknown root template {{{name}}}", template=name)
        return str(roots[name])

    rendered = _TEMPLATE.sub(replace, value)
    if "${" in rendered:
        fail("UNKNOWN_TEMPLATE", f"{label} contains an unresolved template", value=value)
    return rendered


def resolve_path_template(value: str, roots: Mapping[str, Path], *, label: str = "path") -> Path:
    validate_path_template(value, label=label)
    match = _TEMPLATE.match(value)
    assert match is not None
    root_name = match.group(1)
    if root_name not in roots:
        fail("UNKNOWN_TEMPLATE", f"{label} references unavailable root {root_name}")
    root = Path(roots[root_name]).absolute()
    remainder = value[match.end():].lstrip("/")
    candidate = root if not remainder else root.joinpath(*PurePosixPath(remainder).parts)
    return ensure_contained(root, candidate, label=label)


def ensure_contained(root: Path, candidate: Path, *, label: str = "path") -> Path:
    """Resolve a candidate and reject traversal, including through existing symlinks."""
    root = Path(root).absolute()
    candidate = Path(candidate).absolute()
    # Inspect the original path before resolve(): resolving first would erase the
    # very symlink components this check is intended to reject.
    assert_no_symlink_components(root, candidate, label=label)
    resolved_root = root.resolve(strict=False)
    resolved_candidate = candidate.resolve(strict=False)
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError:
        fail("PATH_TRAVERSAL", f"{label} escapes its app-managed root", root=str(root), path=str(candidate))
    # Also inspect resolved components in case a platform resolves reparse points
    # differently from lstat/stat on the original path.
    assert_no_symlink_components(resolved_root, resolved_candidate, label=label)
    return resolved_candidate


def safe_join(root: Path, relative: str, *, label: str = "path") -> Path:
    validate_relative_path(relative, label=label)
    root = Path(root).absolute()
    candidate = root.joinpath(*PurePosixPath(relative).parts)
    return ensure_contained(root, candidate, label=label)


def assert_no_symlink_components(root: Path, candidate: Path, *, label: str = "path") -> None:
    """Reject symlinks and Windows reparse points between root and candidate."""
    root = Path(root).absolute()
    candidate = Path(candidate).absolute()
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        fail("PATH_TRAVERSAL", f"{label} is outside its root")
    def check(current: Path) -> None:
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            fail("UNSAFE_LINK", f"{label} traverses a symbolic link or reparse point", path=str(current))
        attributes = getattr(info, "st_file_attributes", 0)
        if attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            fail("UNSAFE_LINK", f"{label} traverses a Windows reparse point", path=str(current))

    check(root)
    current = root
    for part in relative.parts:
        current = current / part
        check(current)


def validate_roots(roots: Mapping[str, Path]) -> dict[str, Path]:
    """Validate explicit Starter-provided roots; manifests never choose host locations."""
    missing = ROOT_NAMES - roots.keys()
    if missing:
        fail("INVALID_ROOTS", "Missing app-managed roots", roots=sorted(missing))
    supplied = {name: Path(roots[name]).expanduser().absolute() for name in ROOT_NAMES}
    result = {name: path.resolve(strict=False) for name, path in supplied.items()}
    for name, path in result.items():
        if path == Path(path.anchor) or path.name in {"", ".", ".."}:
            fail("INVALID_ROOTS", f"Refusing unsafe {name} root", path=str(path))
        # Do not silently convert a user-supplied symlink root into a different
        # deletion/install target. Parents are Starter-controlled and canonicalized;
        # manifest-controlled descendants are checked again by ensure_contained.
        assert_no_symlink_components(supplied[name], supplied[name], label=f"{name} root")
        if path.exists() and not path.is_dir():
            fail("INVALID_ROOTS", f"The {name} root exists but is not a directory", path=str(path))
    names = list(result)
    for index, left in enumerate(names):
        for right in names[index + 1:]:
            a, b = result[left], result[right]
            if a == b or a in b.parents or b in a.parents:
                fail("INVALID_ROOTS", "Program, data, cache, and log roots must be separate non-nested directories", left=left, right=right)
    return result


def atomic_write(path: Path, data: bytes, *, mode: int = 0o600) -> None:
    """Write and fsync a sibling temporary file, then atomically replace path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(temporary_path, mode)
        except OSError:
            # Windows read-only/ACL semantics differ; the Starter must still place
            # the file in a user-only ACL directory.
            pass
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def remove_tree(path: Path, *, allowed_parent: Path) -> None:
    """Remove a known file/tree without following links or escaping allowed_parent."""
    path = Path(path).absolute()
    parent = Path(allowed_parent).absolute()
    try:
        path.relative_to(parent)
    except ValueError:
        fail("PATH_TRAVERSAL", "Refusing to remove a path outside the allowed parent", path=str(path))
    if path == parent:
        fail("UNSAFE_DELETE", "Refusing to remove the allowed parent itself", path=str(path))
    if not path.exists():
        return
    if path.is_symlink() or getattr(os.lstat(path), "st_reparse_tag", 0):
        fail("UNSAFE_DELETE", "Refusing to recursively remove a symbolic link or reparse point", path=str(path))
    if path.is_dir():
        import shutil
        shutil.rmtree(path)
    else:
        path.unlink()
