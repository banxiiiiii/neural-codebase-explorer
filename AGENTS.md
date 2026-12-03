# Neural Codebase Explorer

Use neural_codebase_explorer_proposal.md as the initial specification. The first
implementation stops at Section 14. Keep later work in separate increments.

- Preserve the Section 6 schema and the one-based, inclusive source ranges.
  Update the API docs and frontend types together when changing contracts.
- Treat imported code as data. Read it inside the configured workspace and
  keep search and source previews on the same completed snapshot.
- Inject embedding backends into tests. Keep pretrained model downloads
  opt-in and use small original fixtures.
- Run the backend and frontend checks in README.md before reporting changes.
- For every phase, write or update a report in `docs/phases/` describing its
  focus, implementation, module responsibilities, verification, and remaining
  limitations. Update ROADMAP.md with actual progress and evidence.
- Keep modules cohesive with explicit interfaces so they can be developed,
  tested, and replaced independently. Avoid unnecessary cross-module coupling.
- Defer manual browser acceptance until the goal features are implemented; the
  user will perform it then. Continue automated checks during implementation.
- Defer human review of benchmark judgments until the system is built and
  integrated. Continue development without waiting for that review; keep labels
  as drafts and results provisional until actual human review occurs.
- Defer live explanation-provider API/model checks to Phase 11 as requested by
  the user. Continue automated API and injected-provider checks during development.
