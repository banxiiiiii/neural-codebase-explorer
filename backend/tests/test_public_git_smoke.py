"""Explicit live-network check. Archive is ephemeral; nothing is executed or committed."""

import os
import re

import pytest

from app.ingestion.git_manager import GithubImporter


@pytest.mark.public_git
@pytest.mark.skipif(os.getenv("NCE_TEST_PUBLIC_GIT") != "1", reason="live public Git download is opt-in")
@pytest.mark.parametrize("source,expected", [
    ("https://github.com/octocat/Hello-World", "README"),
    ("https://github.com/pallets/itsdangerous", "src/itsdangerous/__init__.py"),
])
def test_live_anonymous_github_commit_archive_and_cleanup(tmp_path, source, expected):
    with GithubImporter().prepare(tmp_path, source) as checkout:
        assert re.fullmatch("[a-f0-9]{40}", checkout.commit_sha)
        assert (checkout.path / expected).is_file()
    assert list(tmp_path.iterdir()) == []
