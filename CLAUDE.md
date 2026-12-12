# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

Two independent apps, the offline AI training pipeline, their deployment files and OpenSpec planning artifacts, all in one git repo at the root (no root-level build or task runner):

- `backend/` — FastAPI app, Python 3.14, managed with `uv` (`pyproject.toml` + `uv.lock`).
- `frontend/` — React 19 + TypeScript + Vite 8 app, npm (`package-lock.json`).
- `training/` — offline training pipeline of the AI opponent (PyTorch, ONNX export), Python 3.14 with `uv`, pinned to CPU-only PyTorch. Never deployed; the backend must not import it.
- `infra/` — Bicep template of the production infrastructure (`main.bicep`).
- `.github/workflows/` — `ci.yml` checks pull requests to `main`; `deploy.yml` deploys every push to `main`.
- `scripts/` — `bootstrap.sh`, the one-time Azure setup, run in Azure Cloud Shell.
- `docs/` — `DEPLOYMENT.md` (in Spanish): every manual step of deploying and operating production. Change it together with the script's parameters, the workflow job names or the Bicep outputs.
- `openspec/` — OpenSpec config (`config.yaml`, schema `spec-driven`), `specs/` and `changes/` folders for spec-driven changes.

Run commands from inside the relevant subdirectory.

## Commands

### Backend (`cd backend`)

- Run tests: `./.venv/Scripts/python.exe -m pytest -q` (Windows venv). Prefer it to `uv run pytest`: on this machine Windows App Control blocks the `pytest.exe` launcher that `uv` generates (`Failed to spawn: pytest`, `os error 4551`). `uv run python -m pytest -q` also works.
- Single test: `./.venv/Scripts/python.exe -m pytest tests/test_health.py::test_health -q`
- Dev server: `./.venv/Scripts/python.exe -m uvicorn app.main:app --reload` (serves on port 8000; API routes live under `/api`). Run a single worker and never pass `--workers`: the game registry lives in process memory.

### Training (`cd training`)

- Install: `uv sync`
- Run tests: `uv run python -m pytest -q` (not `uv run pytest`, for the same App Control reason as the backend).
- Single test file: `uv run python -m pytest tests/test_engine.py -q`

### Frontend (`cd frontend`)

- Install: `npm install`
- Dev server: `npm run dev` (Vite, port 5173)
- Build: `npm run build` (runs `tsc -b` then `vite build`, output to `dist/`; `dist/` is generated, don't hand-edit it)
- Lint: `npm run lint` (oxlint, config in `.oxlintrc.json`)
- Type-check only: `npx tsc -b`
- Run tests: `npm test` (Vitest + React Testing Library on jsdom; setup in `src/test/setup.ts`)
- Single test file: `npm test -- src/App.test.tsx`

## Architecture: how the pieces connect

- `backend/app/main.py` has the app factory `create_app()`, the `app` instance and `GET /api/health` (status and deployed version), and mounts the game router. New routes should go under the `/api` prefix so the Vite proxy forwards them.
- Games use one WebSocket, `WS /api/ws` (`backend/app/games/ws.py`). The message types and error codes are documented in `backend/README.md`. Before the start, a game lives only as long as its creator's connection. After the start, the host is an ordinary player, so their leaving or disconnecting does not close the game.
- `backend/app/games/` also has the models, the pure validation rules and the in-memory `GameRegistry`. Tests override the `get_registry` dependency to get a fresh registry.
- Because the registry is process memory, the server must run as a single worker. With more, name uniqueness breaks.
- `frontend/vite.config.ts` proxies `/api` (with `ws: true`) to `http://localhost:8000`, so the frontend uses same-origin URLs. In production there is no proxy: the frontend (Azure Static Web Apps) opens the WebSocket directly to the backend on Azure Container Apps, at the `VITE_WS_URL` set when it is built. Without that variable, `frontend/src/game/socketUrl.ts` uses `/api/ws` on the page's own host.
- `backend/app/settings.py` reads `APP_VERSION` (default `dev`) and `ALLOWED_ORIGINS` (comma-separated, default `http://localhost:5173`). The allowed origins apply to CORS and to the WebSocket handshake, which is rejected for any other `Origin`; a handshake without `Origin` is accepted. Tests override `get_settings`, or set the variables before calling `create_app()`.
- Production runs as a single replica (`maxReplicas: 1`, scaling to zero when idle) on free tiers only. Every deployment ends the games in progress.
- `frontend/src/App.tsx` is the screen state machine (home → form or join → waiting → playing → finished). Screens are in `src/screens/`. Components never use `WebSocket` directly: they go through `src/game/gameSocket.ts`, and tests inject `src/test/FakeWebSocket.ts`.
- `frontend/src/game/validation.ts` mirrors `backend/app/games/validation.py`. The server is the source of truth, so change both together.
- Play vs AI: `create_ai_game` starts a 1 vs 1 game at once against an AI player that has no connection. `backend/app/bot/` holds the numpy port of the `ai-model-format` encoder and sampling (checked against copies of the training fixtures in `backend/tests/fixtures/`), the ONNX Runtime models and level table, the decisions, the single-thread runner with its time limit and fallbacks (backup model, then a random move), and the driver that plays the AI's turns from `_sync_timers` in `ws.py`. AI players never vote. `frontend/src/game/againstAI.ts` mirrors the server's "game against the AI" rule.
- AI models live in `backend/models/` (`AI_MODELS_DIR` overrides it) and ship inside the image; with no usable backup model the mode is off (`aiAvailable` false) and the lobby hides "Play vs AI". Tests never read that folder: `backend/tests/conftest.py` gives every test an empty model set, and tests that need models load the tiny ones in `backend/tests/fixtures/models/`. Adding or replacing models is in `docs/DEPLOYMENT.md`.
- Tests in `backend/tests/` use `fastapi.testclient.TestClient` against `app.main.app` directly; no server needs to be running.

## Conventions

- Frontend TypeScript is strict: `noUnusedLocals`, `noUnusedParameters`, `erasableSyntaxOnly`, and `verbatimModuleSyntax` are on, so type-only imports need `import type`. Run `npm run build` (not just `vite`) to catch type errors, since `vite` alone doesn't type-check.
- Lint rules enforced by oxlint: `react/rules-of-hooks` (error) and `react/only-export-components` (warn).
- OpenSpec: spec-driven changes are proposed and applied through the `openspec-*` skills; `openspec/config.yaml` holds the project-specific constraints for those artifacts. Keep general project documentation out of it.
