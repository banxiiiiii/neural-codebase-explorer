"""Commit-pinned GitHub source materialization; never invokes Git or imported code."""

import gzip
import hashlib
import json
import re
import tarfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import monotonic
from typing import ContextManager, Protocol
from urllib.parse import urlsplit

from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import ImportProblem
from app.ingestion.github_url import github_url
from app.ingestion.remote_http import BoundedReader, Deadline, PublicHTTPS, require_status
from app.schemas.diagnostics import ScanReport


@dataclass(frozen=True)
class GitLimits:
    timeout: float = 60
    download_bytes: int = 32 * 1024 * 1024
    unpacked_bytes: int = 64 * 1024 * 1024
    entries: int = 10_000
    depth: int = 32


@dataclass(frozen=True)
class GitCheckout:
    path: Path
    commit_sha: str
    omissions: ScanReport


class GitImporter(Protocol):
    def prepare(self, workspace: Path, source: str) -> ContextManager[GitCheckout]: ...


def archive_parts(name: str, root: str | None, depth: int) -> tuple[str, ...]:
    # Reject aliases rather than normalizing an unsafe archive path into a safe one.
    parts = tuple(name.removesuffix("/").split("/"))
    if (not parts or len(parts) > depth + 1 or (root is not None and parts[0] != root)
            or len(name.encode("utf-8", errors="surrogatepass")) > 4096
            or any(not part or part in {".", ".."} or "\\" in part or ":" in part
                   or part.endswith((".", " ")) or any(ord(char) < 32 for char in part)
                   or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", part)
                   for part in parts)):
        raise ImportProblem("Repository archive contains an unsafe or unsupported path.")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ImportProblem("Repository archive contains a non-UTF-8 path.") from exc
    return parts


class GithubImporter:
    def __init__(self, *, transport=None, limits: GitLimits | None = None):
        self.transport = transport or PublicHTTPS()
        self.limits = limits or GitLimits()

    @contextmanager
    def prepare(self, workspace: Path, source: str, *, commit_sha: str | None = None):
        canonical = github_url(source)
        owner, repo = canonical.rsplit("/", 2)[-2:]
        deadline = Deadline(monotonic() + self.limits.timeout)
        api = f"https://api.github.com/repos/{owner}/{repo}"
        if commit_sha is None:
            with self.transport.open(api + "/commits/HEAD", deadline,
                                     accept="application/vnd.github.sha") as response:
                require_status(response)
                raw = BoundedReader(response, 128, deadline, "Invalid GitHub commit response.").read()
            try:
                commit = raw.decode("ascii").strip()
            except UnicodeDecodeError as exc:
                raise ImportProblem("Invalid GitHub commit response.") from exc
        else:
            commit = commit_sha
        if re.fullmatch("[0-9a-f]{40}", commit) is None:
            raise ImportProblem("Invalid GitHub commit response.")
        # The API's documented archive endpoint redirects once to codeload.
        with self.transport.open(api + "/tarball/" + commit, deadline,
                                 accept="application/vnd.github+json") as response:
            require_status(response, 302)
            location = response.getheader("Location", "")
        target = urlsplit(location)
        if (target.scheme != "https" or target.netloc != "codeload.github.com"
                or target.query or target.fragment or target.path.lower() not in {
                    f"/{owner}/{repo}/legacy.tar.gz/{commit}", f"/{owner}/{repo}/tar.gz/{commit}",
                }):
            raise ImportProblem("GitHub returned an unsupported archive destination.")
        # Workspace-owned temporary capture is never exposed as a local import.
        try:
            workspace = workspace.resolve(strict=True)
            temporary_directory = TemporaryDirectory(prefix=".nce-git-", dir=workspace)
        except OSError as exc:
            raise ImportProblem("GitHub imports require an existing writable configured workspace.") from exc
        with temporary_directory as temporary:
            staging = Path(temporary)
            staging.resolve().relative_to(workspace)  # Verify recursive-cleanup boundary.
            archive = staging / "archive.tar.gz"
            with self.transport.open(location, deadline) as response:
                require_status(response)
                reader = BoundedReader(response, self.limits.download_bytes, deadline,
                                       "GitHub archive exceeds the 32 MiB download limit.")
                with archive.open("xb") as output:
                    while data := reader.read(64 * 1024):
                        output.write(data)
            path = staging / "source"
            path.mkdir()
            omissions = self._unpack(archive, path, deadline)
            self._verify_python_blobs(api, commit, path, deadline)
            deadline.remaining()
            yield GitCheckout(path, commit, omissions)

    def _verify_python_blobs(self, api: str, commit: str, path: Path, deadline: Deadline) -> None:
        # Archives can apply export substitutions or hydrate LFS. Never attach
        # commit/line links to Python bytes that differ from the actual Git blob.
        with self.transport.open(api + "/git/trees/" + commit + "?recursive=1", deadline,
                                 accept="application/vnd.github+json") as response:
            require_status(response)
            raw = BoundedReader(response, 4 * 1024 * 1024, deadline,
                                "GitHub tree metadata exceeds the 4 MiB limit.").read()
        try:
            tree = json.loads(raw)
            if (tree.get("truncated") is not False or not isinstance(tree.get("tree"), list)
                    or len(tree["tree"]) > self.limits.entries):
                raise ValueError
            blobs = {}
            for entry in tree["tree"]:
                if entry.get("type") == "blob" and entry.get("mode") in {"100644", "100755"}:
                    key, sha = entry["path"], entry["sha"]
                    if not isinstance(key, str) or re.fullmatch("[a-f0-9]{40}", sha) is None or key in blobs:
                        raise ValueError
                    blobs[key] = sha
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise ImportProblem("GitHub tree metadata is invalid, incomplete, or exceeds the entry limit.") from exc
        for file in path.rglob("*.py"):
            deadline.remaining()
            if not file.is_file():
                continue
            digest = hashlib.sha1(f"blob {file.stat().st_size}\0".encode(), usedforsecurity=False)
            with file.open("rb") as contents:
                while data := contents.read(64 * 1024):
                    deadline.remaining()
                    digest.update(data)
            if digest.hexdigest() != blobs.get(file.relative_to(path).as_posix()):
                raise ImportProblem("GitHub archive Python differs from its Git blobs. Use a local folder import.")

    def _unpack(self, archive: Path, destination: Path, deadline: Deadline) -> ScanReport:
        collector = ScanCollector()
        seen: set[tuple[str, ...]] = set()
        root = None
        entries = 0
        try:
            with gzip.open(archive, "rb") as compressed:
                reader = BoundedReader(compressed, self.limits.unpacked_bytes, deadline,
                                       "GitHub archive exceeds the 64 MiB unpacked limit.")
                with tarfile.open(fileobj=reader, mode="r|") as members:
                    for member in members:
                        deadline.remaining()
                        entries += 1
                        if entries > self.limits.entries:
                            raise ImportProblem("GitHub archive exceeds the entry limit.")
                        parts = archive_parts(member.name, root, self.limits.depth)
                        root = parts[0]
                        relative = parts[1:]
                        if parts in seen:
                            raise ImportProblem("Repository archive contains duplicate paths.")
                        seen.add(parts)
                        if not relative:
                            if not member.isdir():
                                raise ImportProblem("Invalid repository archive root.")
                            continue
                        key = PurePosixPath(*relative).as_posix()
                        if member.issym() or member.islnk():
                            collector.add("symlink", key)
                            continue
                        if not member.isdir() and (not member.isfile() or member.issparse()):
                            collector.add("special_file", key)
                            continue
                        target = destination.joinpath(*relative)
                        target.resolve().relative_to(destination.resolve())
                        if member.isdir():
                            target.mkdir(parents=True, exist_ok=True)
                        else:
                            if member.size < 0 or member.size > self.limits.unpacked_bytes:
                                raise ImportProblem("GitHub archive exceeds the unpacked file limit.")
                            target.parent.mkdir(parents=True, exist_ok=True)
                            with members.extractfile(member) as contents, target.open("xb") as output:
                                while data := contents.read(64 * 1024):
                                    deadline.remaining()
                                    output.write(data)
                # Consume trailing gzip data too; padding cannot bypass the byte/deadline budget.
                while reader.read(64 * 1024):
                    pass
            if root is None:
                raise ImportProblem("GitHub returned an empty repository archive.")
        except (OSError, EOFError, tarfile.TarError, ValueError) as exc:
            if isinstance(exc, ImportProblem):
                raise
            raise ImportProblem("Repository archive is invalid or could not be captured.") from exc
        return collector.report({}, complete=True)
