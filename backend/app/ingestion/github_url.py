"""The public-import allowlist and canonical repository identity."""

import re
from urllib.parse import urlsplit

from app.ingestion.file_scanner import ImportProblem


def github_url(source: str) -> str:
    try:
        url = urlsplit(source)
        if (url.scheme != "https" or url.netloc.lower() != "github.com"
                or url.query or url.fragment):
            raise ValueError
        match = re.fullmatch(r"/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})/?", url.path)
        if match is None:
            raise ValueError
        owner, repo = match.groups()
        repo = repo.lower().removesuffix(".git")
        if repo in {"", ".", ".."}:
            raise ValueError
        return f"https://github.com/{owner.lower()}/{repo.lower()}"
    except ValueError as exc:
        raise ImportProblem("Use a public HTTPS GitHub repository URL: https://github.com/owner/repo.") from exc
