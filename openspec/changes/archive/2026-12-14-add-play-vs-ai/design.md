# Design

## Context

See proposal.md - Why. The current state that shapes the approach:

- **One process, one event loop.** The backend is FastAPI on one uvicorn worker, one replica, 0.25 vCPU and 0.5 GiB on Azure Container Apps (Consumption plan, free grant, scales to zero). All games, turn clocks, preparation, vote and inactivity timers run in that loop. Blocking it for even a second freezes every game on the server.
- **Players are names.** `Match` (`backend/app/games/match.py`) identifies players by name strings and knows nothing about connections. Connections are tied to games through `GameRooms` (`rooms.py`), keyed by game name, and messages go out through `fanout.py`. `GameRegistry` keeps games by unique name, ignoring case.
- **Rules that apply to every player in a started game.** `game-preparation` (30 s phase, ready flags), `turn-timer` (clocks, auto-choice on timeout), `inactivity-expulsion` (60 s counter, alert, expulsion) and the end vote in `game-play` (strict majority of the players still in the game, 30 s limit; today in 1 vs 1 a proposal needs the other player's vote). This change leaves AI players out of votes (decision 9).
- **The models.** They come from `add-ai-training-pipeline` as ONNX files, each with a manifest (`ai-model-format`) and a level table. The network has a policy head (one logit per cell) and a value head (win probability per seat plus draw), with input encoded from the mover's view. The exact input and output contract (24 input planes, `policy_logits` and `value`, the manifest and the shared encoder fixtures) is decision 9 of the `add-ai-training-pipeline` design; this design does not repeat it.

## Goals / Non-Goals

**Goals:**
- A 1 vs 1 game against the AI, started in one step, at Easy, Medium, Hard or Very Hard.
- Every bot decision comes from a neural network; the only non-network move is the last-resort random legal move.
- The event loop is never blocked by inference, and production cost stays at zero.
- Games against the bot vary even when the human repeats the same moves.
- Fully testable without trained models.

**Non-Goals:**
- Bots in games with 3 to 5 players, or bots filling seats in lobby games.
- The bot proposing to end a game.
- Adapting the difficulty during a game, or remembering users between games.
- Training models (see `add-ai-training-pipeline`).

## Decisions

### 1. The bot is a seat without a connection

A vs-AI game is an ordinary `Game` with two players: the human, whose seat is tied to their connection as usual, and a bot player whose seat has no connection. `GameRooms` and fanout skip seats with no connection. A `BotDriver`, owned by the game's room, watches the match after every state change and acts when the bot has something to do.

- *Why:* `Match` already works with names only, so the rules, clocks and timers need no special case, and `turn-timer`, `game-preparation` and `inactivity-expulsion` stay unchanged. The only rule that treats AI players differently is the end vote (decision 9), so `Match` is told which players are AI players.
- *Alternative:* the bot as an internal WebSocket client. Rejected: it adds a fake connection, origin checks and serialization for nothing.

### 2. A vs-AI game gets an internal name and is listed last

The server names a vs-AI game with an internal, unique id in a form no user can type (for example a prefix with characters outside the allowed game-name rules), so it never takes a name from the public namespace and never collides with one. That id is the game's `name` in summaries, but the client never shows it.

Every player in a game summary carries `ai` (true for an AI player). Whether a game is "against the AI" is computed from that, never stored: its players still in the game are exactly one user and one or more AI players. One function on the server applies this rule to sort `games_list` (waiting games, then games in progress, then games against the AI, newest first in each group), and the client applies the same rule to draw the "vs AI" row. A `join_game` naming a vs-AI game is rejected with `game_in_progress`, because the game has already started; no new error code is needed.

- *Why:* deriving the category from the players gives the generalization for free: 1 user against N AIs is shown as "vs AI" without any change once games with several AIs exist, and a game with several users and some AIs stays an ordinary game.
- *Alternative:* a `vsAi` flag on the game. Rejected: it can disagree with the players, for example once multiplayer games with AIs exist.
- *Alternative:* a separate registry for vs-AI games. Rejected: games, rooms and timers are built around one registry.

### 3. Starting the game

`create_ai_game` carries `username`, `color`, `difficulty` (`easy`, `medium`, `hard` or `very_hard`), `boardWidth`, `boardHeight` and an optional `timer`. Validation reuses the `create_game` rules for name, color, board and timer, plus `invalid_difficulty`, and is mirrored in `frontend/src/game/validation.ts`. The bot is named after its level ("AI (Easy)", "AI (Medium)", "AI (Hard)", "AI (Very Hard)") and gets a random color different from the human's. The game starts at once as a full game does: random turn order, `game_started`, then the usual preparation phase. The client goes from the form straight to the game screen.

- *Why:* `maxPlayers` is always 2 and nobody else joins, so the game name, the waiting room and the waiting timeout do not apply.

### 4. Inference in the backend process with ONNX Runtime

Models are loaded at startup into ONNX Runtime sessions with `intra_op_num_threads=1` and `inter_op_num_threads=1`. Each decision runs through `await asyncio.to_thread(...)`, with a hard time limit per decision. One model is shared by all games at its level. Spike 1 (in `add-ai-training-pipeline`) confirms that every model of the level table fits in memory (up to 3 AIs per level plus the backup) and that a 30x30 forward pass stays within the limit.

- *Why:* ONNX Runtime releases the GIL while it computes and is about 28 MB, compared with hundreds of MB for PyTorch. One thread avoids oversubscribing 0.25 vCPU. The time limit protects the turn clock: the "fast" mode gives 10 s.
- *Note:* only the forward pass releases the GIL. Encoding and sampling are small numpy operations, kept short on purpose.
- *Alternative:* a separate Azure service (Functions, Azure ML endpoint, Azure OpenAI). Rejected: it either costs money or adds a second thing to run, for a model that fits in the existing container.

### 5. Encoder and decoder in the backend

A numpy encoder turns a `Match` and the seat that is to move into the `board` tensor of the `ai-model-format` contract, and a decoder turns `policy_logits` indexes back into `(row, col)`. They are checked against the shared encoder fixtures from `training/` (a copy lives in `backend/tests/`, and a test keeps the two copies identical). At startup the backend checks each manifest's `formatVersion` and plane list and refuses a model it does not support (see decision 10). The two bot decisions use the contract this way:

```
MARK    encode (bot = seat 0), B = 1   --> policy_logits --> mask, symmetry, sample --> (row, col)
CHOOSE  each candidate applied, encoded from the human's view (the turn passes), B = k
        --> value[:, 1] is "bot wins" (the bot is seat 1 there)              --> index
```

### 6. Timing of the bot's moves

The bot acts after a short random delay (for example 0.5 to 1.5 s) measured from when its turn starts, including inference time: if inference takes longer, no extra wait is added. In preparation the bot declares itself ready after a short random delay.

- *Why:* an instant reply makes it hard for the human to follow the board, and the cell animations need time to show. The bot moves long before any clock, preparation or inactivity limit, so those rules never hit it.

### 7. Level table and sampling

A level table (JSON, from the training pipeline) maps each level to a list of one or more AIs, and names the backup model. Each AI is a model file with, per board-size bucket (small 8-12, medium 13-20, large 21-30), its sampling settings: opening temperature and length, near-best band and temperature. When a game starts, the server picks one of the level's loaded AIs from the game's random source, and that AI plays the whole game; the AI player is still named after the level, so the user cannot tell which one plays. A move is chosen like this:

1. Pick one of the board's symmetries at random (8 for square boards, 4 otherwise), transform the input, run the network, transform the policy back.
2. Mask non-empty cells and turn logits into probabilities.
3. In the bot's first N moves, sample with the opening temperature.
4. After that, keep the moves whose probability is at least the band fraction of the best one, and sample among them with the level's temperature (temperature 0 means uniform among the band, so Hard still plays only top moves).

A clearly dominant move (completing a U, blocking a threat) stays alone in the band, so randomness costs little strength where it matters. The random source is injected: a fresh one per game in production, a seeded one in tests.

- *Why:* repeat-proof variety without weakening Hard, and the same settings the Elo ladder measured. Changing the AI between games adds variety between games, while the level's Elo range keeps the strength the same.
- *Alternative:* switch AI during a game. Rejected: a game would mix styles, and a mid-game switch is hard to test and to reason about.
- *Alternative:* temperature only. Rejected: it makes obvious blunders at Hard.

### 8. Choose phase from the value head

For each candidate U, the bot applies it (disables its cells), checks whether the game is over (then the real result decides), and otherwise encodes the position from the opponent's view, since the turn passes. All candidates go through the network in one batch. The bot's value for a candidate is the opponent's loss probability. Candidates within the near-best band are sampled the same way as moves.

### 9. AI players are left out of end votes

AI players never propose or vote. In `Match`, every count of the vote uses only the players still in the game who are not AI players: the majority (`floor(n / 2) + 1` of those n), the voter count shown in the vote state, the silent players counted as "keep playing" at the time limit, and the attempts (AI players have 0 and gain none when a vote fails). With N users and M AI players, only the N count.

Alone against the AI, n is 1 and the proposer's own vote is a majority, so the vote passes as soon as it is proposed and the game ends by score, as a passed vote does. `Match` therefore checks whether a vote is settled right after a proposal too, not only after a vote.

- *Why:* the owner's rule, and it generalizes to any mix of users and AIs. It also removes a decision the bot would otherwise have to make, so the bot only marks cells and chooses Us.
- *Alternative:* the bot votes using its value head. Rejected by the owner.

### 10. Fallback chain

```
picked AI's model fails to run   --> backup network (named in the level table) for that decision
backup fails too                 --> random legal move or random candidate U, logged as an error
```

A model that fails to load at startup, or whose manifest format version the backend does not support, is logged and left out of its level; the level picks among its remaining AIs, and only a level with none left falls back to the backup. If the picked AI's model fails during a game, that decision uses the backup. If no model loads, the mode is reported as unavailable. Hard uses one forward pass, like the other levels: the owner ruled out any search at play time, lookahead included, so every move comes from the network and its sampling alone (spike 1 showed a 30x30 pass takes about 2 ms, so cost was not the reason).

### 11. Availability flag

The server includes `aiAvailable` (true when at least the backup model loaded) in the reply to `subscribe_lobby`. The client shows "Play vs AI" only when it is true. A `create_ai_game` while the mode is unavailable is rejected with `ai_unavailable`.

- *Why:* the code can be deployed before trained models exist, and a broken model set turns the mode off instead of breaking games.
- *Alternative:* a frontend build flag. Rejected: the frontend and backend deploy separately, so they could disagree.

### 12. Testing without trained models

Unit tests use a fake model interface that returns chosen logits and values, to test sampling, the band, symmetry mapping, the choose phase and fallbacks. Integration tests use a tiny random-weight ONNX network checked into the test fixtures, and drive a full vs-AI game through `TestClient`. Frontend tests use `FakeWebSocket` as usual.

### 13. Interim preview model set

Production first ships the model set already used locally: 11 models from stage-0 checkpoints of `runs/v5`, chosen by the preview ladder (`add-ai-training-pipeline`, 16.2 and 16.5): Very Hard `v5_ckpt_00480`, `00470`, `00450`; Hard `00440`, `00420`, `00400`; Medium `00360`, `00330`, `00320`; Easy `00250`; backup `00340`. Their Elo per bucket is in `levels.json`. The first version of the preview set (one model, `preview470`, with hand-written sampling settings) made Medium almost as strong as Hard. The files are committed: the `backend/.gitignore` lines `models/*` and `!models/README.md` are removed, together with their comment saying that a preview must never reach production. The trained set from `add-ai-training-pipeline` replaces the preview set later, through the same folder.

- *Why:* the mode can be used and checked in production (memory, cold start, move timing on 0.25 vCPU) before training finishes.
- *Trade-off:* the checkpoints are from stage 0 (boards up to 10x10), so the levels are calibrated on a preview ladder and are not final. Easy has one AI, since only one checkpoint falls in its range.

## Risks / Trade-offs

- [Inference is slower than expected on 0.25 vCPU, especially 30x30 with several games at once] → one thread, a time limit and a fallback; spike 1 sizes the network; several bot moves at the same moment are queued in a single-thread executor so they never compete for the CPU.
- [Solo play increases active replica time beyond the free grant] → the replica still scales to zero; usage is watched with the existing Azure cost alerts (`docs/DEPLOYMENT.md`); the mode can be turned off by deploying without models.
- [Models make the image larger and cold start slower] → about 30 MB in total (ONNX Runtime and models); measured in spike 1.
- [Large-board play is weak if training could not make it strong] → the ladder report shows it per size bucket; a later change can restrict vs-AI board sizes.
- [The internal id of a vs-AI game is visible in `games_list`] → it cannot be joined (`game_in_progress`), cannot be typed as a game name, and the client never shows it; tests cover all three.
- [Lobby updates grow with solo play: every vs-AI game sends a `games_list` when it starts and ends] → same cost as any other game; the list is small.
- [Every deployment ends games in progress, vs-AI games included] → same as today; nothing new.
- [The preview AI is weak and its levels are not calibrated] → the trained set replaces it (task 10.3); deploying without models hides the mode.

## Migration Plan

1. Deploy the code with no models: `aiAvailable` is false and the mode is hidden.
2. Commit the local preview set (decision 13) and deploy: the mode appears.
3. Replace the preview set with the models, manifests and level table from `add-ai-training-pipeline`, and deploy.
4. Rollback: redeploy the previous commit, or deploy without models to hide the mode.

## Open Questions

- ~~Whether Hard uses lookahead~~: no, by the owner's rule of no search at play time (decision 10).
