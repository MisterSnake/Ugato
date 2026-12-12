# Tasks

Every implementation task follows the TDD cycle: (1) Red: write the failing test and run it to see it fail; (2) Green: write the minimal code that makes it pass; (3) Refactor: clean up with the suite green. Setup and the final checks carry no production code and say so.

Depends on `add-ai-training-pipeline` for the shared encoding and sampling fixtures, the tiny random-weight test model (task 10.3) and spike 1. The trained models are only needed for task 10.3; task 9.3 deploys the preview set used locally.

## 1. Setup

- [x] 1.1 Dependencies (no production code): add `onnxruntime` and `numpy` to `backend/pyproject.toml` with `uv`, and put the tiny random-weight ONNX model (exported more than once with different seeds, so a level can list several AIs) with its manifests and a test level table into `backend/tests/fixtures/`. Verify: `uv run python -c "import onnxruntime"` works on Python 3.14, and the backend suite still passes.

## 2. Encoding in the backend

- [x] 2.1 Encoder: (1) Red: test the numpy encoder against every shared encoding fixture copied from `training/`; (2) Green: encode a `Match` and the seat to move into the 24-plane tensor; (3) Refactor. Verify: `./.venv/Scripts/python.exe -m pytest -q` passes on every fixture.
- [x] 2.2 Fixture copies: (1) Red: test that the backend copies of the encoding and sampling fixtures match the `training/` copies; (2) Green: copy them; (3) Refactor. Verify: changing one byte in either copy fails the backend suite.
- [x] 2.3 Decoding and symmetries: (1) Red: test policy index to `(row, col)` and the symmetry transforms forward and back; (2) Green: implement them; (3) Refactor. Verify: the tests pass, including 10x8 cell (2, 3) at index 23.

## 3. Models and level table

- [x] 3.1 Manifest checks: (1) Red: test that a model is refused for an unsupported `formatVersion` or a plane list in another order, and accepted otherwise; (2) Green: manifest validation; (3) Refactor. Verify: the tests pass with edited copies of the fixture manifest.
- [x] 3.2 Level table and backup: (1) Red: test that each level maps to its list of AIs, each with its model and per-bucket settings; that a refused or missing model is left out of its level while the level's other AIs stay; that a level with no AI left falls back to the backup; that the bucket follows the larger board dimension (10x10 small, 25x20 large), and that availability is true only while the backup model is loaded; (2) Green: model loading at startup with 1-thread ONNX Runtime sessions; (3) Refactor. Verify: the tests pass with the fixture model and with no models at all.

## 4. Move sampling

- [x] 4.1 Near-best band: (1) Red: run the shared sampling fixtures (kept moves for given probabilities and band), including the forced-move case; (2) Green: masking of non-empty cells and band selection; (3) Refactor. Verify: every sampling fixture passes.
- [x] 4.2 Randomness: (1) Red: test that different seeds give different moves on a near-tie position, that the same seed reproduces the same moves, that the opening temperature applies only to the bot's first N moves, and that a forced move after the opening is played for every seed; (2) Green: injected random source, random symmetry per evaluation, opening temperature and band sampling; (3) Refactor. Verify: the tests pass with fake model outputs.

## 5. Bot decisions

- [x] 5.1 Mark: (1) Red: with a fake model, test that the bot marks the preferred empty cell, never a taken one even when the model prefers it; (2) Green: the mark decision; (3) Refactor. Verify: the tests pass.
- [x] 5.2 Choose a U: (1) Red: test that each candidate is applied and encoded from the human's view, that the candidate with the lowest opponent win chance is chosen, and that a choice that ends the game uses the real result; (2) Green: the choose decision with one batched evaluation; (3) Refactor. Verify: the tests pass, including the "choice that ends the game" scenario.
- [x] 5.3 Votes leave AI players out: (1) Red: in the `match.py` tests, write the new `game-play` scenarios: AI players start with 0 attempts and gain none, the vote state counts only players who are not AI players, AI players are left out of the majority and of the silent votes at the time limit, a voter leaving a game with an AI player, and a proposal alone against the AI passing at once and ending the game by score; run the existing vote tests too; (2) Green: tell `Match` which players are AI players, filter every vote count, and check for a settled vote right after a proposal; (3) Refactor. Verify: the new and the existing vote tests pass.

## 6. Inference runner and fallbacks

- [x] 6.1 Off the event loop: (1) Red: with a fake model that takes 2 s, test through `TestClient` that another game's `mark_cell` gets its `game_state` while the bot is computing; (2) Green: run decisions through a single-thread executor via `asyncio`, with a time limit per decision; (3) Refactor. Verify: the test passes.
- [x] 6.2 Fallback chain: (1) Red: test that a failure of the picked AI's model makes the bot use the backup for that decision, that when every model fails the bot plays a random legal move (or a random candidate U) and logs an error, and that a model slower than the time limit still yields a move within 5 s; (2) Green: the fallback chain; (3) Refactor. Verify: the tests pass and the error log line is checked.
- [x] 6.3 Hard lookahead (only if spike 1 shows it fits): (1) Red: test that Hard checks its top-k cells with the value head in one batch and falls back to its single pass on timeout; (2) Green: implement it; (3) Refactor. Verify: the tests pass. If spike 1 rules it out, record that in the design and tick this task.
  - Not built: the owner ruled out any search at play time (the AI plays from the network and its sampling alone), although spike 1 shows it would fit (a 30x30 pass takes about 2 ms). Recorded in the design, decision 10.

## 7. Game against the AI on the server

- [x] 7.1 Validation: (1) Red: test the `create_ai_game` field rules and the error order (`already_in_game`, `ai_unavailable`, `invalid_username`, `invalid_color`, `invalid_difficulty`, `invalid_board`, `invalid_timer`, `username_taken`), including a username equal to the AI's name; (2) Green: validation in `validation.py`; (3) Refactor. Verify: the tests pass.
- [x] 7.2 Creating and starting: (1) Red: test that a valid request answers `game_started` straight away (no `game_created`), with one of the level's AIs picked from the game's random source and kept for the whole game (each AI of a level gets picked over many games; the same seed picks the same AI), the AI named after its level whichever AI is picked, a color other than the user's, a random turn order and a preparation phase, and that `timer` defaults to `none`; (2) Green: the internal game id, the bot player and the immediate start; (3) Refactor. Verify: the tests pass.
- [x] 7.3 Seat without a connection: (1) Red: test that messages for the game reach only the user and that nothing fails because the AI has no connection; (2) Green: rooms and fanout skip seats without a connection; (3) Refactor. Verify: the tests pass.
- [x] 7.4 Bot driver: (1) Red: with fake clocks and a fake model, test that the AI declares ready 0.5 to 1.5 s after the start, moves no sooner than 0.5 s after its turn begins, acts only on its own turn, and never sends `propose_end` or `vote_end`; (2) Green: the bot driver reacting to state changes; (3) Refactor. Verify: the tests pass.
- [x] 7.5 Leaving: (1) Red: test that `leave_game`, a closed connection and an inactivity expulsion after preparation end the game with the AI as winner and free the user's connection, and that leaving during preparation abandons the game; (2) Green: game end and cleanup for vs-AI games; (3) Refactor. Verify: the tests pass, and the user can send `create_ai_game` again afterwards.
- [x] 7.6 Lobby: (1) Red: test that every player in a game summary carries `ai`; that the "against the AI" rule holds for one user and one AI, one user and several AIs, and not for several users with an AI; that `games_list` orders waiting games, then games in progress, then games against the AI, newest first in each group; that a vs-AI game sends a `games_list` when it starts and when it ends; that `join_game` with its id gets `game_in_progress`; that its existence never blocks a user's game name; that `games_list` carries `aiAvailable`; and that `create_ai_game` is rejected with `ai_unavailable` when no model is loaded; (2) Green: the `ai` flag, the classification function, the ordering and the availability flag; (3) Refactor. Verify: the tests pass, and the existing lobby tests still pass.
- [x] 7.7 Protocol docs: document `create_ai_game`, `difficulty`, `aiAvailable`, the `ai` flag on players, the lobby order, the vote rules with AI players and the new error codes in `backend/README.md`. Verify: every message and error code added by this group appears in the README.

## 8. Frontend

- [x] 8.1 Validation mirror: (1) Red: test in `validation.test.ts` the difficulty values and the rule that the name cannot equal the AI's name; (2) Green: mirror the rules from `validation.py` in `validation.ts`; (3) Refactor. Verify: `npm test` passes.
- [x] 8.2 Socket messages: (1) Red: test with `FakeWebSocket` that `gameSocket` sends `create_ai_game` and exposes `aiAvailable` from `games_list`; (2) Green: the message types and handling; (3) Refactor. Verify: `npm test` passes.
- [x] 8.3 Play vs AI button: (1) Red: test that the button appears with `aiAvailable` true, is hidden with false, is disabled while disconnected, and opens the form without sending anything; (2) Green: the lobby button; (3) Refactor. Verify: `npm test` passes.
- [x] 8.4 "vs AI" lobby rows: (1) Red: test that a game against the AI (same rule as the server: one user and one or more AI players still in it) is drawn as "vs AI" with the user's name and color, each AI player's name and color, board, timer and "In progress", with no "Join" button and without its internal id, and that games with several users keep the ordinary row; (2) Green: the classification helper and the row; (3) Refactor. Verify: `npm test` and `npm run build` pass.
- [x] 8.5 Play vs AI form: (1) Red: test the defaults (Medium, 8 x 8, No timer), blocked submission while client rules fail, buttons locked while waiting, server errors shown on the field, and Cancel returning to the lobby without a message; (2) Green: the form in `src/screens/`; (3) Refactor. Verify: `npm test`, `npm run lint` and `npm run build` pass.
- [x] 8.6 Screen flow: (1) Red: test in `App.test.tsx` that `game_started` after the form opens the game screen with "AI (Medium)" in the player list, and that the winner screen and "Close" work as for other games; (2) Green: the new state in `App.tsx`; (3) Refactor. Verify: `npm test` and `npm run build` pass.

## 9. Deployment

- [x] 9.1 Image (no production code): copy a `backend/models/` folder (models, manifests, level table) into the image in `backend/Dockerfile`, with the folder allowed to be empty. Verify: an image built without models starts and reports `aiAvailable` false; one built with the test model reports true.
- [x] 9.2 Docs: describe in `docs/DEPLOYMENT.md` how to add or replace the models and how to hide the mode by deploying without them, and add the vs-AI flow to the architecture notes in `CLAUDE.md`. Verify: following the guide, a model set can be added and removed.
- [ ] 9.3 Preview models in production (no production code): remove the `models/*` and `!models/README.md` lines and their comment from `backend/.gitignore`, and commit the local preview set in `backend/models/` (`levels.json`, `preview470.onnx`, `preview470.json`, `preview470.README.md`). Fix `preview470.README.md`, which says "Not trained: random weights" and gives Elo 0 although it comes from `ckpt_00470`, so it describes the checkpoint as it is. Update step 1 of "Agregar o reemplazar los modelos" in `docs/DEPLOYMENT.md` (the ignore lines no longer exist) and the last paragraph of `backend/models/README.md`. Deploy. Verify: `aiAvailable` is true in production, the logs show no `AI model ... refused`, a 30x30 move at Hard arrives within the time limit, and the replica stays within 0.25 vCPU and 0.5 GiB.

## 10. Integration checks

- [x] 10.1 End to end with the test model: through `TestClient`, play a full game against the AI with the tiny random-weight model, from `create_ai_game` to `game_over`, with a timer and without one. Verify: the game ends normally, and the AI never broke a rule or lost a turn.
- [ ] 10.2 Manual check: run the dev servers, play against each level with the test model, and check the timing of the AI's moves, the choose phase, that proposing to end the game ends it at once, and that the game shows as "vs AI" at the bottom of a second browser's lobby. Verify: everything behaves as the specs describe.
- [ ] 10.3 Trained models: replace the preview set in `backend/models/` with the models, manifests and level table delivered by `add-ai-training-pipeline`, deleting `preview470.*`, and deploy. Verify: `aiAvailable` is true in production, every AI of the level table is loaded, a 30x30 move arrives within the limits measured in spike 1, and the replica stays within 0.25 vCPU and 0.5 GiB with all models loaded.

## Workflow follow-up

- Archive the change after review, once the trained models are live.
