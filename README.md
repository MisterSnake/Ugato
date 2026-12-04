# U Cat

U Cat is a multiplayer browser game for 2 to 5 players. Players take turns marking cells on a shared board, score a point for each 5-cell U they form, and the game ends when the board is full, when only one player is left, or when the players vote to end it.

It is made of a FastAPI backend, which keeps the games in memory and talks to players over a WebSocket, and a React + TypeScript frontend.

## Prerequisites

| Tool | Version | Where the version comes from |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | any recent release | Manages the backend's Python and dependencies |
| Python | 3.14 | `backend/.python-version`. `uv` downloads it for you if it isn't installed |
| Node.js | `^22.22.2 \|\| ^24.15.0 \|\| >=26.0.0` | The strictest `engines.node` among the frontend's tools: `jsdom`, which the frontend tests use. Vite alone accepts `^20.19.0 \|\| >=22.12.0` |
| npm | bundled with Node.js | Installs the frontend dependencies (`frontend/package-lock.json`) |

If you upgrade dependencies, re-check these minimums in `frontend/node_modules/<package>/package.json`.

## Project layout

```
backend/             FastAPI app: game rules, in-memory game registry, WebSocket API (Python, uv)
frontend/            React 19 + TypeScript + Vite app: the game's screens (npm)
infra/               Bicep template of the production infrastructure on Azure
.github/workflows/   CI for pull requests to main, and deployment of every push to main
scripts/             One-time Azure setup (bootstrap.sh)
docs/                Deployment and operations guide (in Spanish)
openspec/            OpenSpec specs and spec-driven changes
```

Each app is independent and runs from its own folder. There is no root build or task runner.

## Running locally

Use two terminals, both starting from the repo root.

### Backend (terminal 1)

```sh
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

The API serves on port 8000. Open <http://localhost:8000/api/health>; it should return:

```json
{"status":"ok","version":"dev"}
```

Run a single worker and don't pass `--workers`: games live in the server's memory, so each worker would have its own games. Restarting the backend (including a `--reload` after a code change) ends every game.

### Frontend (terminal 2)

```sh
cd frontend
npm install
npm run dev
```

The dev server serves on port 5173 and forwards `/api`, including the WebSocket, to the backend on port 8000. Start the backend first.

## Playing a local game

1. Open <http://localhost:5173> in two browser tabs. Each tab is a separate player.
2. In the first tab, select **Create game**, fill in your name, a color and a game name, and create it.
3. In the second tab, the game appears in the list. Select **Join** and pick a different name and color.
4. The game starts as soon as its last seat is taken. The default is 2 players, so it starts right away.

## Running checks

These are the same checks CI runs on pull requests (`.github/workflows/ci.yml`).

### Backend tests

```sh
cd backend
uv run pytest -q
```

### Frontend lint, tests and build

```sh
cd frontend
npm run lint
npm test
npm run build
```

`npm test` runs Vitest with React Testing Library on jsdom. `npm run build` also type-checks the code (`tsc -b`).

## More documentation

- [`backend/README.md`](backend/README.md): backend configuration (`APP_VERSION`, `ALLOWED_ORIGINS`) and the full WebSocket protocol.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): deploying and operating production on Azure (in Spanish).
- [`openspec/specs/`](openspec/specs/): the behavior of each feature, as specs.

## Troubleshooting

### ``error: Failed to spawn: `uvicorn` `` with `Caused by: program not found`

You ran `uv run` outside `backend/`. Run the backend commands from the `backend/` folder, where `pyproject.toml` is.

### `error: uv trampoline failed to canonicalize script path`

`backend/.venv` was created in another folder and then moved or copied there, for example after moving the whole project. The launchers inside it (`uvicorn.exe`, `pytest.exe`) still point to the old folder. `uv sync` alone doesn't fix it, so delete the environment and create it again from `backend/`:

```sh
rm -rf .venv
uv sync
```

In `cmd.exe`, use `rmdir /s /q .venv` in place of `rm -rf .venv`. Stop the backend first, or the files will be locked.

A terminal that had the old environment activated also shows ``warning: `VIRTUAL_ENV=...` does not match the project environment path `.venv` ``. `uv` ignores it, so you can too. New terminals don't show it.

### `error: Failed to spawn: ...` with `Caused by: ... (os error 4551)`

Windows App Control (Smart App Control) blocked one of the `.exe` launchers that `uv` generates in `.venv/Scripts`. Run the same tool as a module of the environment's Python from `backend/`, which doesn't use those launchers:

```sh
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload
./.venv/Scripts/python.exe -m pytest -q
```

In `cmd.exe`, use backslashes: `.venv\Scripts\python.exe -m pytest -q`.

### The game page loads but can't connect

The backend rejects the WebSocket handshake (HTTP 403) when the page's origin isn't allowed. The only allowed origin by default is `http://localhost:5173`, so opening the page at `http://127.0.0.1:5173` or another address fails. Use `http://localhost:5173`, or set `ALLOWED_ORIGINS` before starting the backend (see [`backend/README.md`](backend/README.md#configuration)).

If the backend isn't running, the connection also fails: check <http://localhost:8000/api/health>.
