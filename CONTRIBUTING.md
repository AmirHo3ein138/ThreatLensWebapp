# Contributing to ThreatLens Webapp

This Software Design project shares one repository for the Python service and
React client. Keep changes reviewable and the local installation reproducible.

## Workflow

1. Start a short-lived branch from current `main`. Choose a descriptive name
   such as `feat/history-filter` or `fix/guest-quota`.
2. Group commits by working change. Pair API behavior with tests. Keep large
   presentation changes and setup documentation independently reviewable.
3. Use an English imperative subject with a conventional prefix. Examples
   include `feat(api): scope reports to the signed-in analyst` and
   `fix(ui): retain the submitted indicator during sign-in`.
4. Run the [verification commands](README.md#development-and-verification).
   Include test results, migration impact and any remaining limitations in
   the pull request. Use synthetic data for screenshots and demonstrations.

## Project conventions

- Use English for code identifiers, comments, documentation, commits and pull
  requests. Keep analyst-facing UI text in Persian. Isolate technical values
  such as hashes, URLs and CIDRs from right-to-left labels.
- Keep provider parsing and scoring in `backend/src/threatlens/core/`. HTTP
  contracts belong in `api/`, orchestration in `services/` and SQLite access in
  `db/`. Add a numbered migration for schema changes and test upgrades.
- Build the web client in `threatlens-frontend/`. Route calls through
  `src/api.js` and keep API keys and authorization decisions on the server.
- Preserve owner checks for every read, count, write and export. Keep private
  labels out of the shared cache. Test the same IOC as two different users.
- Never commit populated environment files, private policy, investigations,
  exports, real credentials or generated dependencies. Keep automated tests
  offline with temporary directories and synthetic provider responses.

## Review checklist

- Does a fresh checkout install and start using the README?
- Does the fourth guest lookup require sign-in after a reload?
- Can the owner reopen a result while another user cannot read its ID?
- Does a valid cache hit avoid provider calls and keep the original timestamp?
- Do local network restrictions apply before external requests?
- Are long technical values, keyboard navigation, empty states and failures
  legible on a narrow screen as well as a desktop?
