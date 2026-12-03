import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from threading import RLock

from app.schemas.diagnostics import IndexDiagnostics
from app.schemas.repository import IndexJob, JobStatus, Repository
from app.storage.models import Snapshot

TERMINAL = {JobStatus.COMPLETED, JobStatus.FAILED}


class SqliteMetadata:
    """SQLite owns publication; a single transaction commits a complete version and job."""

    def __init__(self, path: Path, workspace: Path) -> None:
        self._lock = RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            schema_version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if schema_version not in {0, 1, 2}:
                raise ValueError("Unsupported metadata schema version")
            if schema_version:
                owner = self._db.execute("SELECT value FROM settings WHERE key='workspace'").fetchone()
                if owner is not None and owner[0] != str(workspace.resolve()):
                    raise ValueError("Data directory belongs to a different workspace")
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS repositories (
                    repo_id TEXT PRIMARY KEY, payload TEXT NOT NULL,
                    active_version TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS versions (
                    repo_id TEXT NOT NULL REFERENCES repositories(repo_id),
                    version TEXT NOT NULL, commit_sha TEXT NOT NULL, embedding TEXT NOT NULL,
                    chunking_version TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (repo_id, version)
                );
                CREATE TABLE IF NOT EXISTS files (
                    repo_id TEXT NOT NULL, version TEXT NOT NULL, path TEXT NOT NULL,
                    code TEXT NOT NULL, PRIMARY KEY (repo_id, version, path),
                    FOREIGN KEY (repo_id, version) REFERENCES versions(repo_id, version)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    repo_id TEXT NOT NULL, version TEXT NOT NULL, ordinal INTEGER NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY (repo_id, version, ordinal),
                    FOREIGN KEY (repo_id, version) REFERENCES versions(repo_id, version)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT UNIQUE NOT NULL,
                    repo_id TEXT NOT NULL REFERENCES repositories(repo_id),
                    status TEXT NOT NULL, payload TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS version_diagnostics (
                    repo_id TEXT NOT NULL, version TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(repo_id,version),
                    FOREIGN KEY(repo_id,version) REFERENCES versions(repo_id,version) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS job_diagnostics (
                    job_id TEXT PRIMARY KEY REFERENCES jobs(job_id) ON DELETE CASCADE,
                    index_version TEXT, payload TEXT NOT NULL
                );
                PRAGMA user_version=2;
            """)
            with self._db:
                owner = self._db.execute(
                    "SELECT value FROM settings WHERE key='workspace'"
                ).fetchone()
                if owner is not None and owner[0] != str(workspace.resolve()):
                    raise ValueError("Data directory belongs to a different workspace")
                self._db.execute(
                    "INSERT OR IGNORE INTO settings VALUES ('workspace', ?)",
                    (str(workspace.resolve()),),
                )
        except BaseException:
            self._db.close()
            raise

    def close(self) -> None:
        self._db.close()

    def repositories(self) -> list[Repository]:
        with self._lock:
            return [Repository.model_validate_json(row[0]) for row in self._db.execute(
                "SELECT payload FROM repositories ORDER BY rowid"
            )]

    def jobs(self) -> list[IndexJob]:
        with self._lock:
            return [IndexJob.model_validate_json(row[0]) for row in self._db.execute(
                "SELECT payload FROM jobs ORDER BY sequence"
            )]

    def enqueue(self, repository: Repository, job: IndexJob, history_limit: int) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO repositories(repo_id,payload) VALUES (?,?)",
                (repository.repo_id, repository.model_dump_json()),
            )
            self._write_job(job)
            excess = self._db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] - history_limit
            if excess > 0:
                self._db.execute("""
                    DELETE FROM jobs WHERE job_id IN (
                        SELECT job_id FROM jobs WHERE status IN ('COMPLETED','FAILED')
                        ORDER BY sequence LIMIT ?
                    )
                """, (excess,))

    def save_job_diagnostics(self, job_id: str, version: str | None,
                             report: IndexDiagnostics) -> None:
        with self._lock, self._db:
            self._db.execute("""
                INSERT INTO job_diagnostics VALUES (?,?,?) ON CONFLICT(job_id)
                DO UPDATE SET index_version=excluded.index_version,payload=excluded.payload
            """, (job_id, version, report.model_dump_json()))

    def job_diagnostics(self, job_id: str) -> tuple[str | None, IndexDiagnostics] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT index_version,payload FROM job_diagnostics WHERE job_id=?", (job_id,)
            ).fetchone()
            return (row[0], IndexDiagnostics.model_validate_json(row[1])) if row else None

    def version_diagnostics(self, repo_id: str, version: str) -> IndexDiagnostics | None:
        with self._lock:
            row = self._db.execute(
                "SELECT payload FROM version_diagnostics WHERE repo_id=? AND version=?",
                (repo_id, version),
            ).fetchone()
            return IndexDiagnostics.model_validate_json(row[0]) if row else None

    def _write_job(self, job: IndexJob) -> None:
        self._db.execute("""
            INSERT INTO jobs(job_id,repo_id,status,payload) VALUES (?,?,?,?)
            ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,payload=excluded.payload
        """, (job.job_id, job.repo_id, job.status.value, job.model_dump_json()))

    def save_job(self, job: IndexJob) -> None:
        with self._lock, self._db:
            self._write_job(job)

    def recover_jobs(self) -> None:
        with self._lock, self._db:
            for job in self.jobs():
                if job.status not in TERMINAL:
                    self._write_job(job.model_copy(update={
                        "status": JobStatus.FAILED, "progress": None,
                        "error": "Indexing interrupted by backend restart. Import the folder again.",
                    }))

    def has_version(self, repo_id: str, version: str) -> bool:
        with self._lock:
            return self._db.execute(
                "SELECT 1 FROM versions WHERE repo_id=? AND version=?", (repo_id, version)
            ).fetchone() is not None

    def references(self) -> set[tuple[str, str]]:
        with self._lock:
            return {(row[0], row[1]) for row in self._db.execute(
                "SELECT repo_id,active_version FROM repositories WHERE active_version IS NOT NULL"
            )}

    def activate(self, repository: Repository, snapshot: Snapshot, job: IndexJob) -> None:
        if (
            repository.active_index_version != snapshot.version
            or repository.commit_sha != snapshot.commit_sha
            or job.repo_id != repository.repo_id
            or job.status != JobStatus.COMPLETED
        ):
            raise ValueError("Publication metadata does not describe one completed snapshot")
        with self._lock, self._db:
            if not self.has_version(repository.repo_id, snapshot.version):
                self._db.execute("INSERT INTO versions VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)", (
                    repository.repo_id, snapshot.version, snapshot.commit_sha,
                    json.dumps(asdict(snapshot.embedding)), snapshot.chunking_version,
                ))
                self._db.executemany("INSERT INTO files VALUES (?,?,?,?)", [
                    (repository.repo_id, snapshot.version, path, code)
                    for path, code in snapshot.files.items()
                ])
                self._db.executemany("INSERT INTO chunks VALUES (?,?,?,?)", [
                    (repository.repo_id, snapshot.version, ordinal, chunk.model_dump_json())
                    for ordinal, chunk in enumerate(snapshot.dense.chunks)
                ])
                if snapshot.diagnostics is not None:
                    self._db.execute("INSERT INTO version_diagnostics VALUES (?,?,?)", (
                        repository.repo_id, snapshot.version, snapshot.diagnostics.model_dump_json(),
                    ))
            self._db.execute(
                "UPDATE repositories SET payload=?,active_version=? WHERE repo_id=?",
                (repository.model_dump_json(), snapshot.version, repository.repo_id),
            )
            self._write_job(job)

    def version(self, repo_id: str, version: str) -> tuple[dict, dict[str, str], list[str]]:
        with self._lock:
            header = self._db.execute(
                "SELECT * FROM versions WHERE repo_id=? AND version=?", (repo_id, version)
            ).fetchone()
            if header is None:
                raise ValueError("Active index metadata is missing")
            files = dict(self._db.execute(
                "SELECT path,code FROM files WHERE repo_id=? AND version=? ORDER BY path",
                (repo_id, version),
            ))
            chunks = [row[0] for row in self._db.execute(
                "SELECT payload FROM chunks WHERE repo_id=? AND version=? ORDER BY ordinal",
                (repo_id, version),
            )]
            return dict(header), files, chunks

    def prune_inactive(self) -> None:
        with self._lock, self._db:
            self._db.execute("""
                DELETE FROM versions WHERE NOT EXISTS (
                    SELECT 1 FROM repositories r
                    WHERE r.repo_id=versions.repo_id AND r.active_version=versions.version
                )
            """)
