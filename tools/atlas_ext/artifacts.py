"""Verified downloads and defensive ZIP/tar extraction.

No function in this module invokes a shell. Archive members are copied manually;
``extractall`` is intentionally not used.
"""

from __future__ import annotations

import fnmatch
import hashlib
import hmac
import http.client
import os
import shutil
import stat
import tarfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .errors import AtlasExtensionError, fail
from .paths import atomic_write, safe_join, validate_relative_path

_CHUNK = 1024 * 1024
_REDIRECTS = {301, 302, 303, 307, 308}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path: Path, artifact: Mapping[str, Any]) -> dict[str, Any]:
    """Verify local bytes against the manifest, independently of the transport."""
    path = Path(path)
    expected = artifact.get("sha256")
    if not expected:
        fail("ARTIFACT_NOT_VERIFIED", "Artifact has no SHA-256 digest; refusing installation", artifact=artifact.get("id"))
    verification = artifact.get("verification", {})
    if verification.get("status") != "verified" or verification.get("method") != "recomputed-sha256":
        fail(
            "ARTIFACT_NOT_VERIFIED",
            "Artifact digest has not been recomputed and recorded as verified; refusing installation",
            artifact=artifact.get("id"),
            status=verification.get("status"),
        )
    if not path.is_file():
        fail("DOWNLOAD_FAILED", "Downloaded artifact is missing", artifact=artifact.get("id"), path=str(path))
    actual_size = path.stat().st_size
    expected_size = artifact.get("size")
    if expected_size is not None and actual_size != expected_size:
        fail(
            "SIZE_MISMATCH",
            "Artifact size does not match the pinned metadata",
            artifact=artifact.get("id"), expected=expected_size, actual=actual_size,
        )
    actual_digest = sha256_file(path)
    if not hmac.compare_digest(actual_digest, expected):
        fail(
            "CHECKSUM_MISMATCH",
            "SHA-256 mismatch; the file was not installed. Retry from the pinned URL or report a compromised mirror.",
            artifact=artifact.get("id"), expected=expected, actual=actual_digest,
        )
    return {"id": artifact["id"], "sha256": actual_digest, "size": actual_size}


def _sanitized_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def validate_download_url(url: str, allowed_hosts: set[str], *, allow_insecure_loopback: bool = False) -> None:
    try:
        parsed = urllib.parse.urlsplit(url)
        # Accessing port validates malformed/out-of-range values.
        _ = parsed.port
    except ValueError as error:
        fail("UNSAFE_URL", "Malformed download URL", error=str(error))
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = {item.lower().rstrip(".") for item in allowed_hosts}
    loopback = host in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme != "https" and not (allow_insecure_loopback and parsed.scheme == "http" and loopback):
        fail("UNSAFE_URL", "Downloads require HTTPS (loopback HTTP is only for explicit tests)", url=_sanitized_url(url))
    if host not in allowed:
        fail("UNSAFE_URL", "Download host is not in the artifact allowlist", host=host, allowed=sorted(allowed))
    if parsed.username or parsed.password or parsed.fragment or "\\" in url or any(ord(c) < 32 for c in url):
        fail("UNSAFE_URL", "URL contains credentials, a fragment, backslashes, or control characters")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def http_fetch(
    artifact: Mapping[str, Any],
    destination: Path,
    *,
    timeout: float = 60,
    allow_insecure_loopback: bool = False,
) -> None:
    """Fetch with per-hop HTTPS/host validation and a hard byte limit.

    The caller must call :func:`verify_file` afterwards. Redirects are handled
    manually so every destination is checked before a request is made.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        fail("DOWNLOAD_FAILED", "Refusing to overwrite an existing download path", path=str(destination))
    created = False
    complete = False
    url = str(artifact["url"])
    allowed_hosts = set(artifact["allowedHosts"])
    limit = artifact.get("size") or artifact["maxExtractedBytes"]
    opener = urllib.request.build_opener(_NoRedirect())
    headers = {"User-Agent": "Atlas-Extensions/1.0", "Accept": "application/octet-stream"}
    try:
        for redirect_count in range(6):
            validate_download_url(url, allowed_hosts, allow_insecure_loopback=allow_insecure_loopback)
            request = urllib.request.Request(url, headers=headers, method="GET")
            try:
                response = opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as error:
                if error.code not in _REDIRECTS:
                    fail("DOWNLOAD_FAILED", "Artifact server returned an HTTP error", status=error.code, url=_sanitized_url(url))
                location = error.headers.get("Location")
                error.close()
                if not location:
                    fail("DOWNLOAD_FAILED", "Redirect had no Location header", url=_sanitized_url(url))
                if redirect_count == 5:
                    fail("DOWNLOAD_FAILED", "Too many redirects", url=_sanitized_url(url))
                url = urllib.parse.urljoin(url, location)
                continue
            with response:
                if response.status != 200:
                    fail("DOWNLOAD_FAILED", "Unexpected HTTP status", status=response.status, url=_sanitized_url(url))
                content_length = response.headers.get("Content-Length")
                announced: int | None = None
                if content_length is not None:
                    try:
                        announced = int(content_length)
                    except ValueError:
                        fail("DOWNLOAD_FAILED", "Invalid Content-Length")
                    if announced < 0:
                        fail("DOWNLOAD_FAILED", "Invalid negative Content-Length")
                    if announced > limit or (artifact.get("size") is not None and announced != artifact["size"]):
                        fail("SIZE_MISMATCH", "Announced download size exceeds or differs from pinned metadata", announced=announced, limit=limit)
                total = 0
                with destination.open("xb") as output:
                    created = True
                    while True:
                        chunk = response.read(min(_CHUNK, limit + 1 - total))
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > limit:
                            fail("SIZE_MISMATCH", "Download exceeded its byte limit", limit=limit)
                        output.write(chunk)
                if announced is not None and total != announced:
                    fail("SIZE_MISMATCH", "Download ended before the announced Content-Length", announced=announced, actual=total)
                complete = True
                return
        fail("DOWNLOAD_FAILED", "Too many redirects")
    except AtlasExtensionError:
        raise
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as error:
        fail("DOWNLOAD_FAILED", "Download failed; check network/TLS and retry the pinned URL", error=str(error), url=_sanitized_url(url))
    finally:
        # Only a completely fetched file is returned to verify_file. Partial files
        # are always removed; a verified pre-existing destination is never overwritten.
        if created and not complete and destination.exists():
            destination.unlink()


def _included(path: str, patterns: list[str]) -> bool:
    return not patterns or any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def _member_parts(name: str, strip: int, *, directory: bool = False) -> tuple[str, ...] | None:
    normalized = name.rstrip("/") if directory else name
    validate_relative_path(normalized, label="archive member")
    parts = PurePosixPath(normalized).parts
    if len(parts) <= strip:
        return None
    return parts[strip:]


def _output_path(root: Path, artifact: Mapping[str, Any], parts: tuple[str, ...], seen: set[str]) -> Path | None:
    relative = PurePosixPath(*parts).as_posix()
    if not _included(relative, list(artifact["include"])):
        return None
    destination = PurePosixPath(str(artifact["destination"]), *parts).as_posix()
    key = destination.casefold()
    if key in seen:
        fail("ARCHIVE_INVALID", "Archive contains duplicate or case-colliding output paths", path=destination)
    seen.add(key)
    return safe_join(root, destination, label="archive output")


def _copy_stream(source: Any, destination: Path, expected: int, maximum: int, *, executable: bool = False) -> None:
    if expected > maximum:
        fail("ARCHIVE_TOO_LARGE", "Archive member exceeds the extraction budget", path=destination.name, expected=expected, maximum=maximum)
    destination.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with source, destination.open("xb") as output:
        while True:
            chunk = source.read(min(_CHUNK, maximum + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > maximum or total > expected:
                fail("ARCHIVE_TOO_LARGE", "Archive member exceeded its declared size or extraction budget", path=destination.name)
            output.write(chunk)
    if total != expected:
        fail("ARCHIVE_INVALID", "Archive member size differs from its metadata", path=destination.name, expected=expected, actual=total)
    try:
        os.chmod(destination, 0o755 if executable else 0o644)
    except OSError:
        pass


def extract_archive(artifact: Mapping[str, Any], archive: Path, program_root: Path) -> int:
    """Extract one verified artifact and return the extracted regular-file count."""
    fmt = artifact["format"]
    root = Path(program_root)
    root.mkdir(parents=True, exist_ok=True)
    if fmt == "file":
        if artifact["stripComponents"] != 0 or artifact["include"]:
            fail("INVALID_ARTIFACT", "File artifacts require stripComponents=0 and no include patterns")
        destination = safe_join(root, str(artifact["destination"]), label="artifact destination")
        maximum = int(artifact["maxExtractedBytes"])
        with Path(archive).open("rb") as source:
            # A file destination is a file, not a directory. _copy_stream needs an
            # expected size, which is checked again by verify_file before this call.
            expected = archive.stat().st_size
            _copy_stream(source, destination, expected, maximum, executable=True)
        return 1
    if fmt not in {"zip", "tar.gz"}:
        fail("INVALID_ARTIFACT", "Unsupported artifact format", format=fmt)

    maximum = int(artifact["maxExtractedBytes"])
    strip = int(artifact["stripComponents"])
    seen: set[str] = set()
    total = 0
    files = 0
    if fmt == "zip":
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                # On Windows ZipInfo.__init__ rewrites backslashes in filename to
                # forward slashes. orig_filename retains the central-directory
                # bytes, so validate that original name instead of allowing a
                # hostile archive to become safe merely by being read on Windows.
                archived_name = member.orig_filename
                directory = member.is_dir()
                parts = _member_parts(archived_name, strip, directory=directory)
                if parts is None:
                    continue
                unix_mode = (member.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(unix_mode):
                    fail("UNSAFE_ARCHIVE", "ZIP symbolic links are forbidden", path=archived_name)
                output = _output_path(root, artifact, parts, seen)
                if output is None:
                    continue
                if directory:
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                if member.flag_bits & 0x1:
                    fail("UNSAFE_ARCHIVE", "Encrypted ZIP members are forbidden", path=archived_name)
                total += member.file_size
                if total > maximum:
                    fail("ARCHIVE_TOO_LARGE", "Archive exceeds maxExtractedBytes", maximum=maximum)
                with bundle.open(member, "r") as source:
                    _copy_stream(source, output, member.file_size, maximum - (total - member.file_size), executable=bool(unix_mode & 0o111))
                files += 1
    else:
        with tarfile.open(archive, mode="r:gz") as bundle:
            for member in bundle:
                directory = member.isdir()
                if not (directory or member.isreg()):
                    fail("UNSAFE_ARCHIVE", "Tar links, devices, and special files are forbidden", path=member.name)
                parts = _member_parts(member.name, strip, directory=directory)
                if parts is None:
                    continue
                output = _output_path(root, artifact, parts, seen)
                if output is None:
                    continue
                if directory:
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                total += member.size
                if total > maximum:
                    fail("ARCHIVE_TOO_LARGE", "Archive exceeds maxExtractedBytes", maximum=maximum)
                source = bundle.extractfile(member)
                if source is None:
                    fail("ARCHIVE_INVALID", "Unable to read tar member", path=member.name)
                _copy_stream(source, output, member.size, maximum - (total - member.size), executable=bool(member.mode & 0o111))
                files += 1
    if files == 0:
        fail("ARCHIVE_INVALID", "No files matched the artifact include rules")
    return files


def copy_verified_file(source: Path, destination: Path, expected_sha256: str, *, maximum: int = 10 * 1024 * 1024) -> None:
    """Copy a reviewed repository file after checking its pinned local digest."""
    if source.stat().st_size > maximum:
        fail("ARCHIVE_TOO_LARGE", "Repository package file is too large", path=str(source))
    actual = sha256_file(source)
    if not hmac.compare_digest(actual, expected_sha256):
        fail("CHECKSUM_MISMATCH", "Reviewed package file hash mismatch", path=str(source), expected=expected_sha256, actual=actual)
    temporary = destination.with_name(destination.name + ".tmp")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, temporary)
    os.replace(temporary, destination)
