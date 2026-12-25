"""Small standard-library utilities shared by the CLI."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


PRIVATE_BLOCK_RE = re.compile(r"\[\[private\]\].*?\[\[/private\]\]", re.IGNORECASE | re.DOTALL)
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN(?: [A-Z0-9]+)? PRIVATE KEY-----.*?-----END(?: [A-Z0-9]+)? PRIVATE KEY-----",
    re.IGNORECASE | re.DOTALL,
)
EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])", re.IGNORECASE)
SECRET_RE = re.compile(
    r"(?i)(?:\bsk-[A-Za-z0-9_-]{12,}\b|\b(?:api[_ -]?key|token|secret|password)\s*[:=]\s*[^\s,;]+)"
)
NAMED_SECRET_RE = re.compile(
    r"(?i)\b(?:OPENAI_API_KEY|ANTHROPIC_API_KEY|AWS_SECRET_ACCESS_KEY|GOOGLE_API_KEY)\s*[:=]\s*[^\s,;]+"
)
GITHUB_TOKEN_RE = re.compile(r"(?i)\b(?:github_pat_[A-Za-z0-9_]{16,}|gh[pousr]_[A-Za-z0-9]{16,})\b")
BEARER_TOKEN_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
IPV4_RE = re.compile(r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)")
MAC_USER_PATH_RE = re.compile(r"/Users/[^/\s]+/")
LINUX_USER_PATH_RE = re.compile(r"/home/[^/\s]+/")
WINDOWS_USER_PATH_RE = re.compile(r"(?i)\b([A-Z]):\\Users\\[^\\\s]+\\")
WINDOWS_USER_PATH_FORWARD_RE = re.compile(r"(?i)\b([A-Z]):/Users/[^/\s]+/")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def ensure_private_directory(path: Path) -> None:
    directory_fd = _open_directory_without_symlinks(path, create=True)
    os.close(directory_fd)


def _directory_open_flags() -> int:
    if not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW"):
        raise OSError(errno.ENOTSUP, "Secure descriptor-relative writes are not supported on this platform.")
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def _open_directory_without_symlinks(path: Path, create: bool = True) -> int:
    """Open an absolute directory one component at a time without following symlinks."""

    absolute = Path(os.path.abspath(str(path.expanduser())))
    if not absolute.is_absolute() or not absolute.parts or absolute.parts[0] != os.sep:
        raise OSError(errno.EINVAL, "A secure write requires an absolute POSIX path.")

    flags = _directory_open_flags()
    directory_fd = os.open(os.sep, flags)
    try:
        for component in absolute.parts[1:]:
            if component in {"", "."}:
                continue
            if component == "..":
                raise OSError(errno.EINVAL, "Parent traversal is not allowed in a secure write path.")
            try:
                next_fd = os.open(component, flags, dir_fd=directory_fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(component, 0o700, dir_fd=directory_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        return directory_fd
    except BaseException:
        os.close(directory_fd)
        raise


def _open_parent_without_symlinks(path: Path, create: bool = True) -> tuple[int, str]:
    absolute = Path(os.path.abspath(str(path.expanduser())))
    if absolute.name in {"", ".", ".."}:
        raise OSError(errno.EINVAL, "A secure write requires a file name.")
    return _open_directory_without_symlinks(absolute.parent, create=create), absolute.name


def validate_directory_path_without_symlinks(path: Path) -> Path:
    """Lexically normalize a directory path and reject any existing symlink parent.

    Missing suffix components are allowed so a dry-run can validate a future
    destination without creating it. The writer repeats the descriptor-relative
    validation while creating the directory, closing the substitution window.
    """

    absolute = Path(os.path.abspath(str(path.expanduser())))
    if not absolute.is_absolute() or not absolute.parts or absolute.parts[0] != os.sep:
        raise OSError(errno.EINVAL, "A secure directory path must be absolute.")
    flags = _directory_open_flags()
    directory_fd = os.open(os.sep, flags)
    missing_suffix = False
    try:
        for component in absolute.parts[1:]:
            if component in {"", "."}:
                continue
            if component == "..":
                raise OSError(errno.EINVAL, "Parent traversal is not allowed in a secure directory path.")
            if missing_suffix:
                continue
            try:
                next_fd = os.open(component, flags, dir_fd=directory_fd)
            except FileNotFoundError:
                missing_suffix = True
                continue
            os.close(directory_fd)
            directory_fd = next_fd
        return absolute
    finally:
        os.close(directory_fd)


def _new_temporary_name(filename: str) -> str:
    return f".{filename}.{secrets.token_hex(16)}.tmp"


def _read_entry(parent_fd: int, filename: str) -> tuple[bytes | None, int | None]:
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(filename, flags, dir_fd=parent_fd)
    except FileNotFoundError:
        return None, None
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            raise OSError(errno.EPERM, "Target must be a regular file.")
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read(), stat.S_IMODE(metadata.st_mode)
    finally:
        if fd >= 0:
            os.close(fd)


def _atomic_replace_bytes(
    path: Path,
    value: bytes,
    *,
    expected_before_exists: bool | None = None,
    expected_before_sha256: str | None = None,
    expected_before_mode: int | None = None,
) -> tuple[bytes | None, int | None]:
    """Replace a file through one anchored directory descriptor."""

    parent_fd, filename = _open_parent_without_symlinks(path)
    temporary_name = _new_temporary_name(filename)
    file_fd = -1
    try:
        previous, previous_mode = _read_entry(parent_fd, filename)
        previous_exists = previous is not None
        if expected_before_exists is not None and previous_exists != expected_before_exists:
            raise OSError(errno.ESTALE, "Target existence changed after the approved preview.")
        if expected_before_exists and expected_before_sha256 != sha256_bytes(previous or b""):
            raise OSError(errno.ESTALE, "Target content changed after the approved preview.")
        if expected_before_exists and expected_before_mode is not None and previous_mode != expected_before_mode:
            raise OSError(errno.ESTALE, "Target mode changed after the approved preview.")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        file_fd = os.open(temporary_name, flags, 0o600, dir_fd=parent_fd)
        with os.fdopen(file_fd, "wb") as handle:
            file_fd = -1
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), previous_mode if previous_mode is not None else 0o600)
            os.fsync(handle.fileno())
        os.replace(temporary_name, filename, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        os.fsync(parent_fd)
        return previous, previous_mode
    finally:
        if file_fd >= 0:
            os.close(file_fd)
        try:
            os.unlink(temporary_name, dir_fd=parent_fd)
        except FileNotFoundError:
            pass
        os.close(parent_fd)


def slugify(value: str, fallback: str = "case") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (slug or fallback)[:64]


def atomic_write_json(path: Path, value: Dict[str, Any]) -> None:
    encoded = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    _atomic_replace_bytes(path, encoded)


def atomic_write_bytes(
    path: Path,
    value: bytes,
    *,
    expected_before_exists: bool | None = None,
    expected_before_sha256: str | None = None,
    expected_before_mode: int | None = None,
) -> tuple[bytes | None, int | None]:
    """Replace one entry without following a swapped parent directory."""

    return _atomic_replace_bytes(
        path,
        value,
        expected_before_exists=expected_before_exists,
        expected_before_sha256=expected_before_sha256,
        expected_before_mode=expected_before_mode,
    )


def create_new_bytes(path: Path, value: bytes) -> None:
    """Create one new file without replacing an existing destination."""

    parent_fd, filename = _open_parent_without_symlinks(path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = -1
    created = False
    try:
        fd = os.open(filename, flags, 0o600, dir_fd=parent_fd)
        created = True
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.fsync(parent_fd)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        if created:
            try:
                os.unlink(filename, dir_fd=parent_fd)
            except FileNotFoundError:
                pass
        raise
    finally:
        os.close(parent_fd)


def create_private_directory(path: Path) -> None:
    """Create one private directory through its anchored parent descriptor."""

    parent_fd, filename = _open_parent_without_symlinks(path, create=False)
    directory_fd = -1
    try:
        os.mkdir(filename, 0o700, dir_fd=parent_fd)
        directory_fd = os.open(filename, _directory_open_flags(), dir_fd=parent_fd)
        os.fsync(parent_fd)
    finally:
        if directory_fd >= 0:
            os.close(directory_fd)
        os.close(parent_fd)


def append_line_bytes(path: Path, value: bytes) -> None:
    """Append by replacing the local entry, so another hard link is not mutated."""

    try:
        previous, previous_mode = read_regular_entry(path)
        exists = True
    except FileNotFoundError:
        previous, previous_mode = b"", None
        exists = False
    _atomic_replace_bytes(
        path,
        previous + value,
        expected_before_exists=exists,
        expected_before_sha256=sha256_bytes(previous) if exists else None,
        expected_before_mode=previous_mode,
    )


def read_regular_entry(path: Path) -> tuple[bytes, int]:
    """Read one regular file and its POSIX mode without following path substitutions."""

    parent_fd, filename = _open_parent_without_symlinks(path, create=False)
    try:
        value, mode = _read_entry(parent_fd, filename)
        if value is None or mode is None:
            raise FileNotFoundError(filename)
        return value, mode
    finally:
        os.close(parent_fd)


def read_regular_bytes(path: Path) -> bytes:
    """Read one regular file without following path substitutions."""

    return read_regular_entry(path)[0]


def read_bounded_regular_bytes(root: Path, relative_path: Path, maximum_bytes: int) -> bytes:
    """Read one bounded regular file below ``root`` without following links.

    The caller supplies a lexical relative path. Each directory and the final
    file are opened through anchored descriptors, and ``O_NONBLOCK`` prevents a
    FIFO substituted for the final entry from hanging the process before its
    type can be checked.
    """

    candidate = Path(relative_path)
    if candidate.is_absolute() or not candidate.parts or any(part in {"", ".", ".."} for part in candidate.parts):
        raise OSError(errno.EPERM, "Content source must be a relative path inside the case work directory.")
    if maximum_bytes < 0:
        raise OSError(errno.EINVAL, "Maximum read size must not be negative.")

    directory_fd = _open_directory_without_symlinks(root, create=False)
    file_fd = -1
    try:
        for component in candidate.parts[:-1]:
            next_fd = os.open(component, _directory_open_flags(), dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd

        flags = (
            os.O_RDONLY
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        file_fd = os.open(candidate.parts[-1], flags, dir_fd=directory_fd)
        metadata = os.fstat(file_fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise OSError(errno.EPERM, "Content source must be one regular, non-linked file.")
        if metadata.st_size > maximum_bytes:
            raise OSError(errno.EFBIG, "Content source exceeds the inspectable action limit.")

        chunks = []
        total = 0
        while True:
            chunk = os.read(file_fd, min(8192, maximum_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > maximum_bytes:
                raise OSError(errno.EFBIG, "Content source exceeds the inspectable action limit.")
        return b"".join(chunks)
    finally:
        if file_fd >= 0:
            os.close(file_fd)
        os.close(directory_fd)


def unlink_regular_file(path: Path, expected_sha256: str, expected_mode: int | None = None) -> None:
    """Remove one verified file through an anchored parent descriptor."""

    parent_fd, filename = _open_parent_without_symlinks(path, create=False)
    try:
        current, current_mode = _read_entry(parent_fd, filename)
        if current is None:
            raise FileNotFoundError(filename)
        if sha256_bytes(current) != expected_sha256:
            raise OSError(errno.ESTALE, "Target content changed before removal.")
        if expected_mode is not None and current_mode != expected_mode:
            raise OSError(errno.ESTALE, "Target mode changed before removal.")
        os.unlink(filename, dir_fd=parent_fd)
        os.fsync(parent_fd)
    finally:
        os.close(parent_fd)


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(read_regular_bytes(path).decode("utf-8"))


def redact_text(value: str) -> str:
    """Apply conservative public-export redaction.

    This is a safety net, not a guarantee of anonymity. Explicit private blocks
    are supported so an operator can deliberately exclude sensitive context.
    """

    value = PRIVATE_BLOCK_RE.sub("[REDACTED_PRIVATE]", value)
    value = PRIVATE_KEY_RE.sub("[REDACTED_PRIVATE_KEY]", value)
    value = NAMED_SECRET_RE.sub("[REDACTED_SECRET]", value)
    value = GITHUB_TOKEN_RE.sub("[REDACTED_SECRET]", value)
    value = BEARER_TOKEN_RE.sub("Bearer [REDACTED_SECRET]", value)
    value = SECRET_RE.sub("[REDACTED_SECRET]", value)
    value = EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    value = IPV4_RE.sub("[REDACTED_IP]", value)
    value = PHONE_RE.sub("[REDACTED_PHONE]", value)
    value = MAC_USER_PATH_RE.sub("/Users/[REDACTED_USER]/", value)
    value = LINUX_USER_PATH_RE.sub("/home/[REDACTED_USER]/", value)
    value = WINDOWS_USER_PATH_RE.sub(
        lambda match: f"{match.group(1).upper()}:\\Users\\[REDACTED_USER]\\",
        value,
    )
    value = WINDOWS_USER_PATH_FORWARD_RE.sub(
        lambda match: f"{match.group(1).upper()}:/Users/[REDACTED_USER]/",
        value,
    )
    return value


def escape_markdown_text(value: str) -> str:
    """Render untrusted text literally instead of as active Markdown/HTML."""

    markers = [
        "[REDACTED_PRIVATE]",
        "[REDACTED_PRIVATE_KEY]",
        "[REDACTED_SECRET]",
        "[REDACTED_EMAIL]",
        "[REDACTED_IP]",
        "[REDACTED_PHONE]",
        "[REDACTED_USER]",
    ]
    placeholders = {f"OMREDACTED{index}TOKEN": marker for index, marker in enumerate(markers)}
    for placeholder, marker in placeholders.items():
        value = value.replace(marker, placeholder)
    value = value.replace("\\", "\\\\")
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    value = value.replace("<", "&lt;").replace(">", "&gt;")
    for character in "`*_[]()!":
        value = value.replace(character, f"\\{character}")
    for placeholder, marker in placeholders.items():
        value = value.replace(placeholder, marker)
    return value


def redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    return value
