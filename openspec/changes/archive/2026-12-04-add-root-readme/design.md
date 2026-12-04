# Design

## Context

See proposal.md (Why) for motivation. Constraints that shape the approach:

- The project has two independent apps with no root task runner. Each runs from its own subdirectory, on port 8000 (FastAPI via `uv`) and port 5173 (Vite).
- In development, Vite proxies `/api` (including the WebSocket `/api/ws`) to `http://localhost:8000`, so the page uses same-origin URLs.
- The backend keeps games in process memory, so it must run as a single worker. A restart ends every game.
- The backend accepts CORS requests and WebSocket handshakes only from `ALLOWED_ORIGINS` (default `http://localhost:5173`). A page opened at `http://127.0.0.1:5173` has its WebSocket rejected with HTTP 403.
- `backend/README.md` already documents running, testing, configuration and the full WebSocket protocol. `docs/DEPLOYMENT.md` documents production, in Spanish.
- On at least one Windows machine, `uv run <tool>` has failed in three ways. "uv trampoline failed to canonicalize script path" came from a `backend/.venv` moved from another folder (its launchers kept the old path), and was fixed by deleting `.venv` and running `uv sync` again. Windows App Control blocking a generated launcher (`os error 4551`) persists, and the `.venv` interpreter (`python -m <tool>`) works around it. "program not found" came from running `uv run` outside `backend/`.
- CI (`.github/workflows/ci.yml`) runs `uv run pytest -q`, then `npm run lint`, `npm test` and `npm run build`.
- The project's TDD rule applies to production code. This change adds no production code.

## Goals / Non-Goals

**Goals:**
- A newcomer can go from a fresh clone to playing a local game, and to running the same checks as CI, using only the root README.
- Every command in the README has been run successfully against the current repo.

**Non-Goals:**
- Duplicating the backend's configuration and WebSocket protocol docs, or the deployment guide. The root README links to them.
- Documenting `CLAUDE.md` or OpenSpec workflows beyond a one-line mention in the layout section.
- Single-command startup (for example a root script or `docker compose`).

## Decisions

### Root README as the entry point; link to the detailed docs
The root README covers what the project is, local setup, the checks and troubleshooting. It links to `backend/README.md` for configuration and the protocol, and to `docs/DEPLOYMENT.md` for production.
- *Alternative:* fold the backend reference into the root README. Rejected because the protocol reference is long and belongs with the backend code it describes.

### `backend/README.md` stays; `frontend/README.md` becomes a pointer
`backend/README.md` has real content, and `pyproject.toml` references it. `frontend/README.md` is untouched Vite template text with nothing specific to this project, so it becomes a one-line pointer to the root README.

### `uv run` as the primary backend command, `.venv` path as a troubleshooting fallback
The main instructions use `uv sync`, then `uv run uvicorn app.main:app --reload` and `uv run pytest -q`. These are portable across OSes and match CI. The `.venv` interpreter form goes under Troubleshooting, tied to the exact error messages.
- *Alternative:* use the `.venv` path as the primary command, as `backend/README.md` does. Rejected because it is OS-specific and works around a machine-level issue.

### Node.js minimum from the strictest tool
The README states the strictest `engines.node` among the frontend's dependencies, which is `jsdom`'s (`^22.22.2 || ^24.15.0 || >=26.0.0`), because `npm test` needs it. Vite alone needs less, but a contributor needs the tests to run too.

### Verification in place of a TDD cycle
Since there is no production code, the tasks end with a manual verification pass instead of a Red-Green-Refactor cycle: follow the README step by step and confirm each documented result.

## Risks / Trade-offs

- [README drifts as the project changes] → It links to the detailed docs and does not duplicate them. Changes that touch setup, checks or prerequisites should include a README task.
- [Node or Python minimums change when dependencies are upgraded] → The README says which files the versions come from, so maintainers know where to re-check.
- [`uv run` failing on Windows could confuse readers] → The Troubleshooting entry quotes the exact error text and gives the working fallback commands.
