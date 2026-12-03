import pytest

from app.config import Settings
from app.ingestion.diagnostics import ScanCollector
from app.ingestion.file_scanner import ScanResult


@pytest.fixture
def capture(tmp_path):
    """Controlled source capture with reports; never runs the production scanner."""
    workspace = tmp_path / "workspace"
    (workspace / "repo").mkdir(parents=True)
    settings = Settings(workspace=workspace, data_dir=tmp_path / "data")
    files = {"fixture.py": "def normalize_inputs(values): return values\n"}
    collector = ScanCollector()

    def scanner(root, repository):
        assert root == workspace and repository == workspace / "repo"
        return ScanResult(files.copy(), collector.report(files, complete=True))

    return settings, files, collector, scanner
