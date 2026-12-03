# Native cross-platform development

The same Python/FastAPI backend and React frontend now support native Windows,
Linux, and macOS through separate source-capture adapters. Windows no longer needs
WSL for ordinary local or public-GitHub imports. Native Windows capture and the real
application lifecycle were verified on this host. Linux/macOS CI is configured;
those runs and manual browser acceptance remain pending, not inferred successes.

## One source tree, native environments

Install Python 3.11+ and Node.js 22.12+ on each platform. Python 3.12 is the CI
version; the current Windows verification used Python 3.13.17 and Node 24.22.3.
Dependency installation needs package-registry access. Search defaults require no
LLM key or model download. The optional Jina encoder remains an explicit separate
installation/configuration step.

From the project root, use these commands on any supported platform (`python3`
may be the Python command on Linux/macOS; `py -3` also works on Windows):

```sh
python dev.py setup
python dev.py doctor
```

`setup` creates `.venv-windows`, `.venv-linux`, or `.venv-macos`, installs backend
development dependencies, and runs `npm ci`. It does not install operating-system
packages, Node/Python themselves, model weights, or an LLM service. An existing
directory that lacks the expected native Python is rejected rather than overwritten.
If Linux Python lacks venv support, install that distribution's Python venv package.

Then run two terminals from the project root:

```sh
# Terminal 1: backend with Python reload
python dev.py backend
```

```sh
# Terminal 2: frontend with Vite hot updates
python dev.py frontend
```

Open [the app](http://localhost:5173) and [API documentation](http://127.0.0.1:8000/docs).
Changes to frontend source appear through Vite hot updates. Changes to backend Python
restart the development server and restore completed indexes. These commands bind
to loopback and start development servers, not a public deployment. Stop each with
Ctrl+C. Frontend-only development can run without a backend, but real import/search
actions then show API connection errors.

The helper uses `.local/data-windows`, `.local/data-linux`, or `.local/data-macos`
unless `NCE_DATA_DIR` is already set. This avoids accidentally sharing SQLite/Qdrant
runtime state between OSes. Existing `.local/data` is not moved or deleted. Each
directory still belongs to one configured workspace and one server process.

You can select an existing environment explicitly, for example on this checkout:

```powershell
# Windows: reuse the environment used for current verification
.local/phase1-backend/Scripts/python.exe dev.py --env .local/phase1-backend backend
```

The helper does not activate an environment in your shell; it invokes its native
Python directly. `doctor` reports the selected paths, installed Node version,
and missing setup prerequisites without changing files or downloading anything.

## Editing and previewing on multiple operating systems

Use the same Git repository with a separate working copy/environment on each
machine or OS. Synchronize source changes through Git. Do not copy Python virtual
environments, `node_modules`, runtime databases, or model caches between OSes.
The default Python environment directories are OS-specific, but `node_modules`
contains native tooling and must be installed separately in each working copy.

If one disk checkout is alternated between Windows and WSL/Linux, select its matching
Python environment and rerun `npm ci` when switching OSes. Do not run conflicting
installations against the same `node_modules` simultaneously. Separate working
copies are the simpler option for simultaneous previews. Both development servers
use ports 8000/5173 by default; separate machines have independent localhost addresses.
There is no remote synchronization or cross-machine live-preview service in this
increment.

Editing the app and editing imported repository data are different workflows:
the app code reloads during development, while imported code remains a completed
snapshot. After changing imported Python files, click **Index folder** again to
publish the updated source. Existing result/source versions remain pinned until then.
Sources are parsed as data; no imported Python code or project hooks run.

## Windows capture behavior

`source_policy.py` supplies shared exclusions, byte/file/depth limits, UTF-8 decoding,
and the `ScanResult`/`ImportProblem` interfaces. `file_scanner.py` keeps the public
entry points and existing POSIX descriptor implementation, and dispatches Windows
to `windows_scanner.py`. `windows_handles.py` alone binds Windows APIs through
standard-library ctypes, loaded lazily. No platform-specific package is required.

The Windows adapter:

- Opens the configured local-drive workspace, inspects its handle, and checks its
  normalized final path against the configured workspace before source capture.
- Enumerates directories through `GetFileInformationByHandleEx`, opens one child
  name relative to its parent handle with `NtCreateFile`, and reads through the
  resulting handle. It does not rebuild absolute child paths for reading.
- Uses reparse-open behavior and checks the opened handle's attributes before
  traversing or reading. Junctions, symbolic links, mount points, and other reparse
  entries are skipped under the existing `symlink` diagnostic code.
- Rechecks handle metadata after enumeration, so a directory replaced by a junction
  is not followed. An already opened directory remains the source of enumeration
  and child lookup when its old pathname is renamed/replaced.
- Applies shared source limits and exclusions, skips Windows hidden attributes,
  rejects stream/device/alias names, and preserves exact UTF-8 bytes and CRLF text.

Supported scope is ordinary local-drive folders; NTFS was exercised here. UNC
shares, device/extended-namespace workspace paths, arbitrary filesystem drivers,
and cloud placeholders/reparse-backed folders are not certified or followed as
fallbacks. Use a regular local folder outside those aliases. Windows ACL errors
produce bounded read diagnostics; the app does not elevate privileges. Hard links
remain ordinary file entries, matching the POSIX policy. Multi-file capture is not
a filesystem-wide transaction: the saved snapshot records the exact bytes captured.

The implementation follows Microsoft's documentation for
[relative native file opens](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntcreatefile),
[directory-handle enumeration](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_both_dir_info),
[final handle paths](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew),
and [Windows namespace rules](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file).
These primitives and deterministic race tests support the documented local-user
boundary; no claim of protection against arbitrary malicious kernel/filter drivers
or all concurrent filesystem mutation is made.

## Verification and remaining acceptance

```sh
python dev.py check
```

This runs the ordinary backend suite, backend/helper lint, frontend tests, and the
production build. It disables live/pretrained test opt-ins and explanation generation
for checks. Actual CI includes backend and frontend jobs on Windows, Ubuntu, and macOS.
OS-specific primitive tests run on their relevant hosts; ordinary production import/
search/reindex/restart journeys run on all three.

See [increment evidence](phases/phase-10a-cross-platform.md) for actual results.
Clean installation on other machines, Linux/macOS CI execution, user browser acceptance,
human benchmark review, and live explanation-provider checks remain in Phase 11.
