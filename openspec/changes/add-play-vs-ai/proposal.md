# Proposal

## Why

A user can only play when another person creates or joins a game, so someone alone gets nothing out of the site. A "Play vs AI" mode lets one user start a 1 vs 1 game at once against a trained neural network opponent at three difficulties. It runs inside the backend that already exists, so production cost stays at zero. The models come from the change `add-ai-training-pipeline`.

## What Changes

- A "Play vs AI" button on the home screen opens a form with name, color, difficulty (Easy, Medium, Hard, Very Hard), board size and timer. Submitting it sends a new `create_ai_game` message. The game starts at once: no game name, no waiting room, no waiting timeout.
- The server creates a 1 vs 1 game with a bot seat that has no connection. The bot plays under the usual game rules: it declares itself ready in the preparation phase, and marks cells and chooses Us on its turn.
- AI players take no part in end votes: they never propose or vote, and a vote counts only the players who are not AI players (with N such players and M AI players, only the N count). Alone against the AI, the user's proposal therefore passes at once and ends the game by score.
- The bot's decisions come only from neural networks run with ONNX Runtime inside the backend process. Inference runs off the event loop on one thread with a time limit. The bot also waits a short minimum time before each move, so its moves do not land instantly.
- A level table maps each difficulty to one or more AIs (distinct models of similar strength); each game picks one of them at random, which plays the whole game. Each AI has its own move-sampling settings: board symmetry randomization, opening temperature, a near-best band and temperature. Two games with the same human moves are very unlikely to repeat (a probabilistic promise).
- In the `choose` phase, the bot uses the value head to compare the candidate Us.
- Fallbacks: if a model fails to load or run, it uses a backup network; if everything fails, it plays a random legal move, logged as an error.
- vs-AI games are listed in the lobby, at the bottom of the list, shown as "vs AI" with the user and the AI player, and cannot be joined. The rule is general: a game whose players still in it are exactly one user and one or more AI players counts as a game against the AI.
- The server tells clients whether the vs-AI mode is available. The button shows once a usable model set is deployed. The first set is the preview set already used locally: 11 stage-0 checkpoints chosen by the preview ladder, one or more per level (Easy, Medium, Hard, Very Hard), plus the backup. The trained models from `add-ai-training-pipeline` replace it once they pass their gate.

## Capabilities

### New Capabilities
- `ai-game`: creating and running a 1 vs 1 game against the AI: the form, the `create_ai_game` message and its errors, difficulty, the bot seat, the immediate start, and leaving or ending such a game.
- `ai-opponent`: how the bot behaves in a game: readiness, timing of moves, choosing Us, staying out of votes, difficulty levels, randomness and fallbacks.

### Modified Capabilities
- `game-lobby`: player summaries say which players are AI players; games against the AI are listed last and shown as "vs AI" rows; the home screen shows a "Play vs AI" button when the mode is available, and the server reports whether it is available.
- `game-play`: end votes, their attempts and their counts consider only the players who are not AI players.

## Impact

- Backend: a new bot module (encoding, inference, sampling, level table, fallbacks), changes to `ws.py`, `rooms.py`, `registry.py` and fanout for a seat without a connection, and validation of `create_ai_game` in `validation.py`.
- Frontend: home screen button, "vs AI" lobby rows, a vs-AI form, validation mirrored in `validation.ts`, and the `App.tsx` flow from the form straight to the game screen.
- New backend dependency: `onnxruntime` (about 28 MB, with Python 3.14 wheels). The ONNX models (about 0.5 MB each), their manifests and the level table go into the backend image (`backend/Dockerfile`). The image is built from the repository, so the model files are committed: the exclusion of `backend/models/` in `backend/.gitignore` is removed.
- Backend `match.py`: vote counting, attempts and the vote state leave AI players out.
- Protocol: new `create_ai_game` message, availability flag and `ai` flag on each player of a game summary, documented in `backend/README.md`.
- Production stays within the free grant: same container (0.25 vCPU, 0.5 GiB), one replica. More solo play means more active replica time, which counts against the free grant.
- Until `add-ai-training-pipeline` delivers trained models, the code is tested with a random-weight ONNX network, and production runs the preview set (`preview470`), whose levels are not calibrated to Elo ranges.
