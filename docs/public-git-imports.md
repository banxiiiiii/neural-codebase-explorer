# Public GitHub imports

Select **Public GitHub repository** under **Import from**, enter
`https://github.com/owner/repo`, and select **Import repository**. Imports use the
current default-branch commit. Jobs progress through `CLONING`, `SCANNING`,
`PARSING`, `EMBEDDING`, `INDEXING`, then `COMPLETED` or `FAILED`.

Only public `github.com` repositories are supported. Trailing `.git` and slash
are accepted; casing is normalized for identity. Credentials, explicit ports,
non-HTTPS schemes, queries, fragments, nested web paths, and other hosts are
rejected before enqueue. Private repositories, custom refs, enterprise hosts,
and submodule fetching are outside this increment. Moved repositories require
their current canonical URL rather than automatic redirects.

The existing API schema accepts:

```json
{"source_type": "public_git", "source": "https://github.com/owner/repo"}
```

The response is 202 with `repo_id` and `job_id`. Duplicate pending canonical URLs
share a job. Reimport fetches the current default branch again. The same commit,
captured manifest, and chunking/embedding configuration reuse stored vectors;
a new Git commit creates a new index version even if its Python is unchanged.

## Commit and source consistency

The importer resolves HEAD to a full Git SHA before requesting its exact archive
and tree metadata. Materialized Python must match that commit's regular Git blob
IDs. Transformed Python, such as archive export substitutions or hydrated LFS
content differing from Git blobs, fails with an instruction to use local import.
Truncated/incomplete tree metadata fails validation. Archive export rules may
exclude files; only materialized, accepted files become searchable.

Public snapshots, results, and source responses carry the real commit SHA. Local
imports retain `snapshot:<hash>`. The existing scanner, parser, diagnostics,
embedding, and atomic storage publication pipeline handles both source types.
Failed acquisition/reindex leaves the previous completed snapshot available.
Restart restores source, vectors, jobs, and reports without network access or
document re-embedding.

**Open source** reads captured files with the search version. **View at commit
on GitHub** uses the result's commit, encoded path, and inclusive line anchors.
Stale internal source/diagnostic requests return 409 after a replacement publishes.

## Transport and capture

This is a source-archive import rather than a Git working-copy clone. No Git
installation, credential helper, hooks, builds, imports, or scripts run.
`CLONING` represents bounded remote source acquisition. GitHub's documented
[commit endpoint](https://docs.github.com/en/rest/commits/commits#get-a-commit),
[archive endpoint](https://docs.github.com/en/rest/repos/contents#download-a-repository-archive-tar),
and [tree endpoint](https://docs.github.com/en/rest/git/trees#get-a-tree) supply
metadata/content. Only the archive API's redirect to the same repository/SHA on
`codeload.github.com` is accepted; no automatic redirect following is enabled.

Requests are anonymous verified HTTPS to `api.github.com` and `codeload.github.com`.
Every resolved address must be public; private/local/reserved/multicast addresses
and private-address tunneling forms are blocked. Connections use a checked numeric
address with the original TLS hostname, avoiding a second DNS lookup at connection
time. Environment HTTP proxies and credentials are not used. Networks requiring
an explicit proxy may be unable to import. DNS waiting is bounded; a daemon resolver
may finish later if the OS lookup stalls. Socket shutdown bounds slow response
headers/bodies at the shared deadline.

| Budget | Default |
| --- | --- |
| Acquisition deadline | 60 seconds across metadata, archive, unpacking, and verification; local work checks it between bounded operations |
| Commit response | 128 bytes |
| Compressed archive | 32 MiB |
| Unpacked tar stream, including headers/padding | 64 MiB |
| Recursive tree metadata | 4 MiB, complete response required |
| Archive entries / tree items | 10,000 |
| Path depth | 32 components below the archive root |
| Accepted Python | Existing 128 KiB/file, 500 files, 4 MiB total, 2,000 chunks |

Regular files are written into a private `.nce-git-*` temporary directory inside
the configured workspace. No tar extraction method creates links or restores
owner/permission metadata. Symlinks/hardlinks and special/sparse files are omitted
and counted in scanner diagnostics. Absolute, traversing, duplicate, ambiguous,
non-UTF-8, and unsupported cross-platform paths fail the import. Archive executable
bits are ignored. The production scanner subsequently reads via POSIX descriptors.

The workspace must exist and be writable. Temporary capture is removed after
normal scanning and handled failures, including limits/invalid archives. A hard
process termination can leave an ignored `.nce-git-*` folder. Stop the backend and
remove only known abandoned import folders when reclaiming that space. Such folders
are rejected as local import paths and never restored as active source. Interrupted
jobs still recover as failed jobs; automatic staging-orphan cleanup is not provided.

Archive link/special findings merge into the existing bounded scanner report.
Failures before scanning can have unavailable diagnostics and an actionable job
error instead. Anonymous rate limits apply; a normal attempt makes three API
requests and one archive request. Missing/private/empty repositories, rate limits,
timeouts, unsafe/invalid archives, blob mismatches, and limits have safe errors.

## Verification

Normal README tests use original in-memory archives and injected transports;
they require no network. The production archive-to-scanner case now runs on native
Windows and POSIX using their respective capture adapters.
Enable the separate live smoke test explicitly to download a tiny public archive,
verify its resolved commit/tree, and clean up without executing/committing source:

```sh
cd backend
NCE_TEST_PUBLIC_GIT=1 python -m pytest -m public_git
```

See the [Phase 5 report](phases/phase-05-public-git.md) for acquisition evidence and
the [10A report](phases/phase-10a-cross-platform.md) for native Windows capture/API
verification. Windows no longer requires WSL. Browser acceptance and Linux/macOS
CI execution remain pending. [Development setup](cross-platform-development.md).
