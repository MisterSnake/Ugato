# Design

## Context

See proposal.md - Why. The constraints that shape the approach:

- **The game.** Perfect information, no chance. A turn marks one empty cell; a 5-cell U pentomino (notch not checked) scores 1 point and disables its cells; a mark that completes several Us goes through a `choose` phase. Boards are 8x8 to 30x30 (width >= height), 2 to 5 players. The rules live in `backend/app/games/board.py` and `backend/app/games/match.py`.
- **Where the model runs.** Inside the existing backend process on Azure Container Apps (0.25 vCPU, 0.5 GiB, one worker, one replica). That is the subject of `add-play-vs-ai`, but it limits the network size here.
- **Training hardware.** The owner's laptop (AMD Ryzen AI 7 350: 8 cores, AVX-512, 23 GB RAM, no usable CUDA GPU) and free Kaggle notebooks (about 30 GPU hours a week, sessions of about 12 hours, P100 or 2x T4, only about 4 CPU cores). Nothing may cost money.
- **No hand-written strategy.** Every decision about where to play comes from a neural network. Code may encode the rules of the game, never a strategy.
- **Project rules.** Strict TDD, English everywhere, `uv` for Python.

## Goals / Non-Goals

**Goals:**
- A pipeline that turns compute time into 1 vs 1 models for any board size from 8x8 to 30x30, and picks several of them for each of Easy, Medium and Hard, with measured strength gaps between levels.
- A network built for up to 5 players, so a later change can fine-tune multiplayer play without starting over.
- Training rules that are provably the server's rules.
- Runs that survive the end of a Kaggle session.

**Non-Goals:**
- Running anything in Azure, or changing production. The models reach production through `add-play-vs-ai`.
- Training for 3 to 5 players (only the input and value shapes are ready for it).
- Hand-written heuristics, imitation of a hand-written bot, or an opening book.
- Hyperparameter search beyond what the spikes and the ladder need.

## Decisions

### 1. A separate `training/` app

Training code goes into a new top-level `training/` folder with its own `pyproject.toml` and `uv.lock`, not into `backend/`.

- *Why:* PyTorch is hundreds of MB and is not needed in production. Keeping it out of the backend keeps the production image small and the backend's dependencies unchanged.
- *Alternative:* a `backend/training` package with optional dependency groups. Rejected: it couples two release cycles, and it is easy to import training code into the server by mistake.

### 2. A tensor game engine, held to the server's rules by shared tests

The engine stores a batch of games as tensors `[B, planes, H, W]` and steps all of them at once on the GPU (or CPU). Finding a U is a convolution: the live cells of the mover, convolved with the four U kernels (the notch is a 0 in the kernel), equal 5 exactly where a U is complete. Marking and disabling are scatters; legal moves are the empty mask. Boards of mixed sizes are padded to a bucket size, with an on-board mask.

Rule equivalence is enforced with one set of test cases: board positions and moves with their expected results (candidate Us in the server's order, scores, end of game), stored as data files and run against both `board.py`/`match.py` and the tensor engine.

- *Why:* self-play speed decides whether training fits the Kaggle quota. On Kaggle the GPU is fast but the CPU has only about 4 cores, so an engine in plain Python would keep the GPU idle. Shared test cases keep a second copy of the rules safe.
- *Alternatives:* reuse `board.py` directly (correct by construction, but one game at a time in Python, far too slow); a JAX library such as `pgx` (the game is not in it, and JAX would add a second framework).

### 3. Network shape

A small fully convolutional residual network: starting point 6 residual blocks of 32 channels with 3x3 convolutions (about 110k parameters, about 0.5 MB as float32). The final size is set by spike 1.

- **Input planes, from the mover's view:** for each seat in turn order relative to the mover (mover, next, next+1, ...; padded to 5 seats): live cells and disabled cells; plus empty cells, cells of players who left, seat-present flags, the on-board mask, each seat's score and the board fill ratio as constant planes. The exact layout is in decision 9.
- **Policy head:** a 1x1 convolution to one logit per cell; non-empty cells are masked out (by the caller at inference, see decision 9).
- **Value head:** global average and max pooling, a small MLP, then one win probability per seat (softmax over seats, plus a draw output).
- **Score-margin head:** predicts the final score difference per seat; used only as a training signal.

- *Why:* convolutions and global pooling make one network work on every board size. A U fits in a 3x3 window, so local patterns are easy to learn. Relative seats and one value per seat make the same shapes valid for 2 to 5 players.
- *Alternatives:* one network per board size (too many to train); a transformer (heavier at inference, harder on 0.25 vCPU); a scalar value (only works for 2 players).

### 4. Self-play from scratch with Gumbel search

Self-play uses Gumbel AlphaZero-style search with few simulations per move (start at 16, tuned by spike 2). Training targets: the search's improved policy, the game result for the value head, and the final score margin for the auxiliary head. Data augmentation uses the board's symmetries: 8 for square boards, 4 for rectangular ones (flips and the 180-degree turn). The early-move sampling temperature and Dirichlet-style noise used in self-play are training settings only.

- *Why:* there is no teacher, because no hand-written bot is allowed, so the network must improve from its own games. Gumbel search still improves the policy with very few simulations, which cuts self-play cost by an order of magnitude compared with classic AlphaZero. Points are scored during the game, so the score-margin head gives a much denser learning signal than the final result alone and speeds up the slow start of training from scratch.
- *Alternatives:* classic AlphaZero with hundreds of simulations (too expensive for the quota); policy-gradient methods such as PPO (no search at training time, noisier); imitation of a heuristic bot (ruled out by the owner).

### 5. Curriculum over board size

Training starts on 8x8 to 10x10 and widens the size range in stages, up to 30x30, while still mixing in smaller boards. A stage ends when the ladder shows the largest new size has stopped improving.

- *Why:* a 30x30 game has about 14 times the moves and cells of an 8x8 one, so a 30x30 self-play game costs about 200 times more. Small boards teach the local U tactics cheaply, and the convolutional network carries them over to larger boards.
- *Consequence:* checkpoints from early stages have never seen large boards. Only checkpoints from after the final stage can be level candidates (see decision 7).

### 6. Runs survive Kaggle sessions

Every N iterations the run saves the network, the optimizer state, the replay buffer, the random states and the stage of the curriculum. A run started with a previous output as input resumes exactly. Checkpoints are kept, not overwritten, because the ladder needs them.

- *Promotion gate:* a candidate becomes the new best only if it wins more than 55% of an evaluation match against the current best (sides and board sizes balanced). Self-play always uses the current best.

### 7. Elo ladder and level selection

A round-robin between the uniform random player (Elo 0) and every checkpoint from after the final curriculum stage, run separately for small (8-12), medium (13-20) and large (21-30) boards. Every player in the ladder plays with production's move-sampling settings for the level it is tried for: symmetry randomization, opening temperature, near-best band and temperature, as defined in `add-play-vs-ai`.

Each level gets a target Elo per bucket, about 200 apart (about a 75% win rate between neighbours), and a range of target plus or minus a margin (for example 60 Elo), so ranges never overlap. Hard's target sits around the best checkpoint's rating. Then every candidate checkpoint is tried in each level's range, with its temperatures tuned per bucket until it lands inside the range on every bucket. Each level keeps up to a configured maximum of AIs (3 to start), preferring candidates far apart in training (different stages, or different runs) because they play less alike. A model belongs to one level only. The result is a level table and a report:

```json
{
  "medium": [
    { "model": "ckpt_0310.onnx", "settings": { "small": {...}, "medium": {...}, "large": {...} } },
    { "model": "ckpt_0355.onnx", "settings": { ... } },
    { "model": "run2_ckpt_0290.onnx", "settings": { ... } }
  ],
  "easy": [ ... ], "hard": [ ... ], "backup": "ckpt_0120.onnx"
}
```

More AIs can come from extra training runs started with a different random seed. Each run costs Kaggle quota again, so the first version uses checkpoints of one run and adds runs only if the quota allows.

- *Why:* checkpoint strength grows unevenly and depends on board size, so evenly spaced checkpoints would not give even levels. Randomness changes strength, so the ladder must measure exactly what production plays. Several AIs per level, picked at random per game in production, add variety between games on top of the randomness inside a game; the shared range keeps the level's strength the same whichever AI plays.
- *Alternative:* one model weakened only by temperature. Rejected: high temperature makes obviously bad moves, while an earlier checkpoint is weaker in a more natural way.

### 8. ONNX export and manifest

Each chosen checkpoint is exported to ONNX (policy and value outputs only; the score-margin head is dropped), with a JSON manifest: model format version, input plane order, output names and shapes, board sizes trained on, Elo per size bucket, training commit and checkpoint id. The level table refers to models by file name. The exported model is checked against the PyTorch model on the same positions before it is accepted.

Each export also writes `<model>.README.md`, generated from a Markdown template filled with the same data as the manifest (the run's configuration, curriculum history, ladder ratings and the exported network's parameter count). The fixed parts of the template (architecture diagram, plane table, design decisions with their reasons, usage example) are written once, in English, and kept next to the export code. Generating the README instead of writing it by hand keeps it true for every retrained model. A check compares the README's facts with the manifest and the network, and rejects the export when they differ.

- *Why:* ONNX Runtime is about 28 MB compared with hundreds of MB for PyTorch, so production can run the model without PyTorch. The manifest lets the backend refuse a model whose format it does not understand.

### 9. Model input/output contract

This is the `ai-model-format` contract between a model and any program that runs it (the backend in `add-play-vs-ai`, the training pipeline itself, the ladder). The model sees only tensors, never game objects or messages.

```
Match --> encoder --> board [B,C,H,W] --> ONNX model --> policy_logits, value --> decoder --> move
```

**Input: `board`**, float32, shape `[B, C, H, W]`.

- `B` (dynamic): positions evaluated at once (1 for a move, k for k candidate Us).
- `H`, `W` (dynamic): the real board height and width, 8 to 30.
- `C` = 24 planes, always from the mover's view: seat 0 is the player about to move, seat 1 the next in turn order, and so on. Cells are 0 or 1 unless stated.

| Planes | Contents | Count |
|---|---|---|
| 0-4 | live (not disabled) cells of seat 0..4 | 5 |
| 5-9 | disabled cells of seat 0..4 | 5 |
| 10 | empty cells | 1 |
| 11 | cells of players who left, live or disabled | 1 |
| 12 | on-board mask: 1 on the board, 0 in padding (training only; all 1 at inference) | 1 |
| 13-17 | seat 0..4 present: constant 1 or 0 over the plane | 5 |
| 18-22 | seat 0..4 score, normalized as `score * 5 / (H * W)`: constant over the plane | 5 |
| 23 | board fill ratio, `non-empty cells / (H * W)`: constant over the plane | 1 |

Seats beyond the number of players are all zeros with "present" 0, so 1 vs 1 uses seats 0 and 1 only. A player who left keeps a seat in the order (for later multiplayer use) with "present" 0, and their cells are in plane 11, not in planes 0-9.

Deliberately not in the input: colors and names (only "whose" matters), the U notch (the rules never check it), clocks and the timer mode (time is the caller's concern), and the turn phase (the caller builds the choose phase and votes from the two outputs).

**Outputs:**

| Name | Shape | Meaning |
|---|---|---|
| `policy_logits` | `[B, H * W]` | raw score per cell, row-major (`index = row * W + col`); not masked: the caller masks non-empty cells and does all sampling |
| `value` | `[B, 6]` | probabilities summing to 1: seat 0..4 wins, then draw. In 1 vs 1 only seat 0, seat 1 and draw are non-zero in practice |

The score-margin head is removed at export.

**Manifest** (`<model>.json`, next to `<model>.onnx`):

```json
{
  "formatVersion": 1,
  "input": { "name": "board", "planes": ["live_0", "live_1", "...", "fill_ratio"] },
  "outputs": { "policy": "policy_logits", "value": "value" },
  "maxSeats": 5,
  "boardSizes": { "min": 8, "max": 30 },
  "elo": { "small": 0, "medium": 0, "large": 0 },
  "checkpoint": "<checkpoint id>",
  "trainingCommit": "<git sha>"
}
```

`formatVersion` changes whenever the planes, their order, their normalization or the outputs change. A caller refuses a model whose `formatVersion` or plane list it does not support.

**Shared encoder fixtures.** The encoder exists twice: in PyTorch in `training/` and in numpy in `backend/`. If they disagree on a single plane, the model sees a different game and plays badly without any error. So the encoding is pinned by fixture files: a game position (board, scores, turn order, mover, players who left) as JSON and the expected tensor. Both encoders' test suites run every fixture, together with the decoding of `policy_logits` indexes back to `(row, col)` and of the board symmetries. The fixtures live in `training/` and are copied into the backend's tests; a test in each suite checks the two copies are identical.

- *Why the caller masks and samples:* masking, symmetry, temperature and the near-best band are production behavior (difficulty and randomness) that must be testable without a model, and they change without retraining.
- *Alternative:* masking inside the ONNX graph. Rejected: the mask would still be needed by the caller for sampling, so it would live in two places.

### 10. Spikes come first

- **Spike 1 (inference):** export a random-weight network of the starting size to ONNX and time one forward pass and a batch of 3 on 8x8, 15x15 and 30x30, with one thread, in the production container image limited to 0.25 vCPU and 0.5 GiB, and measure the memory of one loaded model and of 10 (3 levels x 3 AIs plus the backup). If a 30x30 pass takes more than about 1 s, shrink the network (for example 4 blocks of 16 channels). If 10 models do not fit next to the app in 0.5 GiB, lower the maximum of AIs per level, or load models on first use and unload those not used for a while.
- **Spike 2 (throughput):** self-play games per hour with the tensor engine on a Kaggle T4, per size bucket. It sets the simulation count and the curriculum budget.

### 11. Tests and CI

TDD applies to the pipeline code: engine, encoding, search, gate, ladder, export and manifest. Neural network training itself cannot be test-driven, so tests check deterministic parts (with fixed seeds) and small end-to-end runs (a few iterations on 8x8 complete and produce a valid checkpoint). CI runs the `training/` tests with CPU-only PyTorch.

## Risks / Trade-offs

- [Self-play from scratch starts slowly; the first useful model may take more of the quota than planned] → score-margin head, small boards first, Gumbel search with few simulations; spike 2 measures the budget before the full run.
- [Large-board strength may stay weak because most training is on small boards] → the ladder measures each size bucket; if large boards stay weak, `add-play-vs-ai` can restrict vs-AI board sizes in a later change.
- [Strength gaps too small for three levels] → temperature can widen gaps; if the ladder spans less than about 400 Elo, Easy uses the earliest post-curriculum checkpoint with a higher temperature.
- [The tensor engine drifts from the server's rules] → shared test-case files run against both; a rule change in the backend requires adding cases.
- [Kaggle quota or terms change] → the pipeline also runs on the laptop's CPU, only slower; nothing depends on Kaggle beyond compute.
- [The CI job slows down because of PyTorch] → CPU-only wheels, small tests, and a dependency cache.
- [Model files in the backend image make the build and cold start slower] → each model is about 0.5 MB; ONNX Runtime adds about 28 MB.

## Migration Plan

No production change. The pipeline's output (the ONNX models of every level and the backup, their manifests and READMEs, the level table and the ladder report) is handed to `add-play-vs-ai`, which copies them into the backend image. A new model set replaces the old one by a normal deployment; rolling back means redeploying the previous commit.

## Open Questions

- Final network size and simulation count: set by spikes 1 and 2.
- Exact Elo gap, range margin, temperatures and number of AIs per level: set by the ladder and by spike 1's memory figures.
