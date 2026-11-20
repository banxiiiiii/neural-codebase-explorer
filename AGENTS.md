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
