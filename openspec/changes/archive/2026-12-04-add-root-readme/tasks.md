# Tasks

> This change is documentation-only and adds no production code (see design.md, "Verification in place of a TDD cycle"). Each group still follows a Red-Green-Refactor shape. **Red:** run the commands the section will document and confirm the README doesn't cover them correctly yet. **Green:** write the section. **Refactor:** tighten the wording and re-run every documented command exactly as written.
>
> The first version of this change was written against a stale checkout (the branch was at the first commit, before the game was merged). The branch is now based on `origin/main` at `a75a874`, and the tasks below replace the earlier ones.

## 1. Root README: intro, prerequisites, layout

- [x] 1.1 Red: confirm the root `README.md` describes the project as unplayable scaffolding. Read the prerequisite sources: `backend/.python-version` = 3.14; `engines.node` in `frontend/node_modules/vite`, `vitest` and `jsdom` (the strictest is jsdom's `^22.22.2 || ^24.15.0 || >=26.0.0`).
- [x] 1.2 Green: rewrite the intro (what U Cat is and how it is played), Prerequisites (each version with its source) and Project layout (`backend/`, `frontend/`, `infra/`, `.github/workflows/`, `scripts/`, `docs/`, `openspec/`). Verify every listed version matches the sources from 1.1.
- [x] 1.3 Refactor: re-read for accuracy and brevity. Verify the game description matches `openspec/specs/game-play/spec.md`.

## 2. Root README: running locally and playing

- [x] 2.1 Red: start the backend and the frontend. Record that `GET http://localhost:8000/api/health` returns `{"status":"ok","version":"dev"}`, that `http://localhost:5173` serves the U Cat page, and that two WebSocket clients through the Vite proxy can create and join a game and both receive `game_started`.
- [x] 2.2 Green: write "Running locally" (two terminals, ports 8000 and 5173, the single-worker rule, the Vite proxy) and "Playing a local game" (two browser tabs on `http://localhost:5173`). Verify by following only the README.
- [x] 2.3 Refactor: make command blocks copy-pasteable (one command per line, `cd` paths relative to the repo root).

## 3. Root README: checks, further docs, troubleshooting

- [x] 3.1 Red: run `uv run pytest -q` in `backend/`, and `npm run lint`, `npm test` and `npm run build` in `frontend/`, and record that they pass. Confirm the `uv run` trampoline error, and that the `.venv` fallback passes. Confirm that a WebSocket handshake with `Origin: http://127.0.0.1:5173` is rejected with HTTP 403.
- [x] 3.2 Green: write "Running checks" (the same steps as CI), "More documentation" (links to `backend/README.md`, `docs/DEPLOYMENT.md` and `openspec/specs/`), and "Troubleshooting" (the `uv run` failures with `.venv` fallbacks, and the rejected WebSocket when the page is opened from another origin). Verify each documented command runs as written.
- [x] 3.3 Refactor: check that each troubleshooting entry quotes the exact symptom before giving the fix.

## 4. Frontend README pointer

- [x] 4.1 Red: confirm `frontend/README.md` still contains the Vite template text, and that `backend/README.md` is the backend reference (kept unchanged).
- [x] 4.2 Green: replace `frontend/README.md` with "See the root [README](../README.md) for setup and run instructions." Verify the relative link resolves and `backend/README.md` has no diff.

## 5. End-to-end verification

- [x] 5.1 In a fresh clone, follow the root README from top to bottom without outside knowledge. Verify both servers start, `/api/health` returns `ok`, a game can be created and joined through the dev server, and the backend and frontend checks pass. Fix the README if any step needs knowledge it doesn't provide.

## Workflow follow-up

- Archive the change after review.
