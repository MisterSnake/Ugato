# Proposal

## Why

The repository has no root `README.md`, so someone who opens the repo has no human-facing entry point. The setup knowledge is spread out: `backend/README.md` is the backend reference (run, test, configuration, WebSocket protocol), `docs/DEPLOYMENT.md` covers production, `CLAUDE.md` is written for an AI assistant, and `frontend/README.md` is still untouched Vite template text. U Cat is now playable, so the project needs one page that explains what it is and how to play it and work on it locally.

## What Changes

- Add a root `README.md` in English that documents the project as it exists today:
  - What U Cat is: a multiplayer browser game where players take turns marking cells on a shared board and score a point for each 5-cell U they form.
  - Prerequisites: `uv`, Python 3.14 (pinned in `backend/.python-version`, provisioned through `uv`), Node.js `^22.22.2 || ^24.15.0 || >=26.0.0` (the strictest `engines.node` among the frontend's tools, from `jsdom`), and npm.
  - Project layout: `backend/`, `frontend/`, `infra/`, `.github/workflows/`, `scripts/`, `docs/`, `openspec/`.
  - How to run the backend (port 8000, a single worker) and the frontend (port 5173, which proxies `/api` and the WebSocket to the backend) in two terminals, and how to play a local game with two browser tabs.
  - How to run the checks CI runs: backend `pytest`; frontend lint, tests and build.
  - Pointers to `backend/README.md` (configuration and WebSocket protocol) and `docs/DEPLOYMENT.md` (production, in Spanish).
  - Troubleshooting: the Windows `uv run` failures and their `.venv` fallback, and the WebSocket being rejected when the page is opened from an origin other than `http://localhost:5173`.
- Replace the Vite template content of `frontend/README.md` with a short pointer to the root README.
- Keep `backend/README.md` as it is. It is the backend reference, and the root README links to it.

Out of scope: changing any code, the backend README's content, or `docs/DEPLOYMENT.md`.

## Capabilities

### New Capabilities

None. This is a documentation-only change with no spec-level behavior, so the change sets `skip_specs: true`.

### Modified Capabilities

None.

## Impact

- New file: `README.md` (repo root).
- Modified files: `frontend/README.md`, and one sentence in `CLAUDE.md` that blamed the trampoline error for `uv run pytest` failing (the cause on this machine is Windows App Control).
- No changes to source code, APIs, dependencies, build configuration or deployment.
- Changes that alter local setup, the checks or the prerequisites should update the root README.
