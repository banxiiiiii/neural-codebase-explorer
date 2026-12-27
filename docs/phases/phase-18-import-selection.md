# Phase 18 · Local selection and GitHub links

## Focus

Make folder, single-file and public GitHub imports visible together. Let users
review a selection before starting a job and keep each mode's draft when switching.
Selecting a file must capture only that file within the configured workspace.

## Implementation and boundaries

- `frontend/src/imports.tsx` presents three labeled choices with native browse
  buttons for the local modes. `main.tsx` holds independent values. Cancel leaves
  the field unchanged. Typed entry remains available if the dialog fails.
- `frontend/src/api.ts` and `backend/app/schemas/repository.py` define the
  [picker and import contracts](../api-contract.md#local-selection-and-single-file-imports-phase-18).
  Existing folder and GitHub identities are unchanged.
- `native_picker.py` handles loopback and origin checks, one active dialog,
  timeout and validation. `picker_dialog.py` runs the Tk file or folder dialog
  in a separate interpreter on the local desktop. Demo mode omits the route.
- `indexing_worker.py` dispatches explicit single-file jobs. `file_scanner.py`
  and `windows_scanner.py` recheck the selected path and open that file through
  anchored handles. Invalid content fails the attempt. Search and preview use
  the same completed snapshot and preserve inclusive source line ranges.

## Verification

On Windows 11, `python dev.py --env .local/phase1-backend check` passed outside
the sandbox after three Windows junction fixtures could not be created inside it.
Backend tests had 342 passes, 4 skips (POSIX and opt-in network) and 5 deselections.
Both Ruff checks, 35 frontend tests, TypeScript and the Vite build passed.
Starlette reported an existing TestClient deprecation warning.

The new tests inject the picker and offline encoder. They cover cancellation,
workspace policy, invalid data, concurrent requests, one-file indexing and source
retrieval after deletion. Native Windows checks cover hidden files and junctions.
An additional local HTTP check used Vite and Uvicorn on temporary ports with an
injected selection and returned HTTP 200 with the expected relative folder name.
The isolated interpreter imported Tk successfully.

## Remaining work

Manual Windows dialog and browser acceptance remain deferred. Check folder,
file and cancel behavior on the interactive desktop during final acceptance.
Public links support public GitHub default branches only. No live GitHub or model
checks were enabled. Electron packaging and the two-second first-search target
remain separate work. This increment leaves the embedding pipeline unchanged.
