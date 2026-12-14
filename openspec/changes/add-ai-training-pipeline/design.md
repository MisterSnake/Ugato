# Design

## Context

See proposal.md - Why. The constraints that shape the approach:

- **The game.** Perfect information, no chance. A turn marks one empty cell; a 5-cell U pentomino (notch not checked) scores 1 point and disables its cells; a mark that completes several Us goes through a `choose` phase. Boards are 8x8 to 30x30 (width >= height), 2 to 5 players. The rules live in `backend/app/games/board.py` and `backend/app/games/match.py`.
- **Where the model runs.** Inside the existing backend process on Azure Container Apps (0.25 vCPU, 0.5 GiB, one worker, one replica). That is the subject of `add-play-vs-ai`, but it limits the network size here.
- **Production plays with the network alone.** No search runs at play time (owner's decision, 2026-12-10): every AI move comes from the network's outputs plus the level's sampling settings. Search is a teacher used only in training, so training must make the network alone strong, and evaluation must measure the network alone.
- **Training hardware.** The owner's laptop (AMD Ryzen AI 7 350: 8 cores, AVX-512, 23 GB RAM, no usable CUDA GPU). Free Kaggle notebooks (about 30 GPU hours a week, sessions of about 12 hours, P100 or 2x T4, only about 4 CPU cores) are optional extra compute. Nothing may cost money.
- **No hand-written strategy.** Every decision about where to play comes from a neural network. Code may encode the rules of the game, never a strategy.
- **Project rules.** Strict TDD, English everywhere, `uv` for Python.

## Goals / Non-Goals

**Goals:**
- A pipeline that turns compute time into 1 vs 1 models for any board size from 8x8 to 30x30, and picks several of them for each of Easy, Medium, Hard and Very Hard, with measured strength gaps between levels.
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

Self-play uses Gumbel AlphaZero-style search with few simulations per move (16; more only if the evaluation of the network alone shows a gain). Training targets: the search's improved policy, the game result for the value head, and the final score margin for the auxiliary head. Data augmentation uses the board's symmetries: 8 for square boards, 4 for rectangular ones (flips and the 180-degree turn). The early-move sampling temperature and Dirichlet-style noise used in self-play are training settings only.

- *Why:* there is no teacher, because no hand-written bot is allowed, so the network must improve from its own games. Gumbel search still improves the policy with very few simulations, which cuts self-play cost by an order of magnitude compared with classic AlphaZero. Points are scored during the game, so the score-margin head gives a much denser learning signal than the final result alone and speeds up the slow start of training from scratch.
- *Alternatives:* classic AlphaZero with hundreds of simulations (too expensive for the quota); policy-gradient methods such as PPO (no search at training time, noisier); imitation of a heuristic bot (ruled out by the owner).

**Noise in the action played (2026-12-10).** The published method plays the action with the best Gumbel noise + logit + transformed Q, so the action is a sample of the improved policy. Here the noise keeps its full scale when picking the actions to consider, but `SearchConfig.final_noise` scales it when halving and picking the action played, and is 0 by default: self-play and the gate play the best considered action. Measured with the 16-simulation search of a checkpoint trained 146 iterations on boards up to 10x10, on 8x8, 8x10 and 10x10:

| `final_noise` | vs a random player | vs its own network without search | distinct self-play games of 40 |
|---|---|---|---|
| 0 | 93% | 84% | 40 |
| 0.1 | 93% | 63% | 40 |
| 0.25 | 89% | 63% | 40 |
| 0.5 | 85% | 48% | 40 |
| 1 (published) | 75% | 33% | 40 |

- *Why:* with 64 to 100 nearly equal options, the full noise often overrides the search, so self-play games were full of near-random moves and the gate compared two noisy players: its promotions were mostly luck, and matches between checkpoints showed no progress. Games still differ without the final noise, because the considered actions keep theirs. Measured without it, the first run had in fact improved (checkpoint 146 scored 72%, 63% and 68% against checkpoints 10, 50 and 100, 120 distinct games each, about +/-6%).
- *Self-play keeps a reduced noise:* `SelfPlayConfig.final_noise` replaces the search's own in self-play and is 0.25; the gate and every evaluation play with 0. With 0 in self-play too, a session from iteration 146 to 230 kept passing the gate (7 promotions) while getting worse against unusual play: without search the network fell from 92% to 72% against a random player on small boards, from 95% to 65% on 16x16 and from 90% to 60% on 25x25, and with search from 96% to 91%. Clean self-play games only show the positions good play leads to, and players, like the random player, make moves outside them. At 0.25 the noise only decides between nearly tied moves (89% against a random player in the table above), so games keep visiting unusual positions without many poor moves.
- *Alternatives:* noise only in the opening moves (games already differ, but later positions stay narrow); a share of random moves throughout self-play (the next step if 0.25 is not enough).

**Full noise first (2026-12-11).** Self-play plays with the published full final noise (`SelfPlayConfig.early_final_noise` 1.0) for the first 150 iterations of a run (`early_iterations`), and with the reduced 0.25 after. The first run trained with section 11's settings (noise 0.25 from the start) got worse instead of better: its network alone won 51% of games against the random player at iteration 10 and 40% at iteration 20, and the gate stopped promoting after iteration 2. Short runs from random weights, 10 iterations each, measured the network alone against the random player (120 games on 8x8 to 10x10, about +/-8%):

| Settings | Seed 0 | Seed 1 |
|---|---|---|
| Section 11 defaults | 44% | 78% |
| No opponent pool | 80% | 87% |
| Self-play final noise 1.0 | 95% | 95% |
| Margin weight 0 | 91% | 93% |
| First run's code (noise 1.0, margin normalized by area) | 88% | - |

- *Why:* with little noise, an early network's self-play games are narrow, so the network learns a policy that only fits them and plays worse elsewhere, the effect the 146 to 230 session showed later. Because the gate judges the network alone, no trained network is promoted and self-play stays narrow. The 0.25 setting was measured on a network trained 146 iterations, never from random weights; the first run improved steadily with full noise for its first 146 iterations, hence 150.
- *Alternatives:* a fixed 1.0 (once the network is decent its searched moves are weaker: 75% against the random player instead of 89% at 0.25, in the first table of this decision); lowering the noise at a curriculum stage change (stages are judged by hand, so the switch would depend on when the owner moves the run on).

**Q rescaled per node (2026-12-11).** The improved policy is `softmax(logits + sigma(completed Q))` with `sigma = (c_visit + max visits) * c_scale * q`, where `q` is the completed Q rescaled to [0, 1] by the node's own minimum and maximum (`SearchConfig.rescale_q`; `rescale_values` in mctx), not by the fixed range -1 to 1. *Superseded the same day:* `rescale_q` is false by default, and `c_scale` 1.0 does the job (see "A search that improves on its network"). Sequential halving scores the considered actions with the same transform of the completed Q.

- *Why:* on the fixed range, one mark changes Q by a few hundredths, so sigma moved the logits by about 0.1 to 0.3, the improved policy stayed about as flat as the prior, and the policy head had nothing to learn. `runs/v2` stopped promoting after iteration 23 and its policy loss stayed at 3.38 to 3.40 for 125 iterations, as `runs/main`'s did for 300 and the 16, 32 and 64-simulation branches' did. On 2,945 positions of v2's buffer, the iteration-23 network's prior had an entropy of 3.42, the same as uniform over the about 40 legal moves, the targets 3.31, and both picked the same top move in 9% of positions. With targets made again by the same network over 18 games on 8x8 to 10x10, rescaling raised the KL from the prior from 0.081 to 0.698, lowered the targets' entropy from 3.41 to 2.79 and raised the top move's probability from 0.107 to 0.325.
- *Alternatives:* a larger `c_scale` without rescaling (the right value would depend on how much Q varies, which changes with the board and the stage); more simulations (16, 32 and 64 gave the same flat policy loss).
- *Result:* `runs/v3` (rescaling on, from random weights) stayed flat from iteration 10 to 47, and the 10-iteration check (task 14.2) lost the head-to-head to the run without it (49% and 40%).

**A search that improves on its network (2026-12-11).** The plateau of `runs/main`, `v2` and `v3` had one cause: the search used in self-play had stopped being stronger than the network alone, so its targets taught nothing new. The settings that broke it, all defaults now:

- *`c_scale` 1.0* (`SearchConfig`, was 0.1). At 0.1, `sigma` moved the logits by a few tenths: the improved policy was nearly the prior (KL 0.016 on 120 positions of iteration 160). A search with all legal moves considered gave the same top move in 100% of 60 positions at 0.1 and at 1.0, so the value head was consistent; the earlier low agreement between two searches (8 to 35%) came from the random choice of the 8 considered moves. Against the same network alone (iteration 240, 120 games on 8x8 to 10x10): 48% at 0.1 (2 wins, 112 draws, 6 losses), 64% at 1.0 (33, 87, 0).
- *Score utility* (`SearchConfig.score_weight` 0.5, `score_scale` 2 points; KataGo's). A position's value for the search is `(win value + w * tanh(margin / score_scale)) / (1 + w)`, the margin from the margin head (`Network.search_evaluate`) or, at the end, from the real scores. Self-play of iteration 240 drew 43 games in 48, and with win/draw/loss alone every move of a drawn line had the same value. At iteration 240 it added nothing measurable (62% against 64%); it is kept because the margin head improves as games become decisive.
- *Chosen-move policy target* (`SelfPlayConfig.policy_target`, "chosen"): one-hot on the move the search chose, not its improved policy. From iteration 160, a network trained on the chosen moves of 128 games beat its start 60% (98 wins, 93 draws, 49 losses), against 52% with the improved policy on the same games. The target is the search's choice even when the move played is a sampled opening mark.
- *Sampled openings instead of noise* (`SelfPlayConfig.opening_moves` 8 sampled from the improved policy, `final_noise` 0, `early_iterations` 0). With final noise 0.25 the noise decided many targets (with 16 simulations, sequential halving ends on one action, ranked with the noise), and with chosen-move targets and no opening sampling, games became so alike that the value loss fell from 0.66 to 0.16 in 40 iterations.
- *Less reuse of each position:* a buffer of 50,000 positions and 60 training steps per iteration (about 3.5 samples per position over its life, was about 6).
- *Self-play by the latest network and no gate* (`SelfPlayConfig.player` "latest", `GateConfig(games=0)` in `RunConfig`): `v2`'s gate kept iteration 23's network playing for 100 iterations. The evaluation of the network alone (decision 12) picks the checkpoint to export.
- *Learning-rate drops* (`TrainConfig.learning_rate_drops`, pairs of iteration and rate; none by default, given per run). `runs/v5` dropped to 3e-4 at iteration 290 and to 1e-4 at 340.
- *Result:* `runs/v5`, resumed from `v4`'s iteration 240 with these settings (`runs/v5.json`). The network alone, against `runs/main`'s checkpoint 280 (small, medium, large share of points): 55-57%, 54-56%, 53-54% on the plateau; 64%, 60%, 63% at iteration 310; 76%, 77%, 78% at iteration 390, and 87%, 84%, 81% against the random player. Its value loss stayed at 0.6 to 0.75 (self-play games kept being decided).
- *Not done:* rescaling the completed Q, more simulations, larger boards, a bigger network: none was needed.

**Self-play opponents (2026-12-10). By default 25% of self-play games pit the trained network against an opponent from a pool: the uniform random player, earlier checkpoints of the same run, and the network itself with the published method's full final noise. Only the positions where the trained network moves become examples; its value and margin targets are its own seat's result. As an option, a share of games (0 by default) starts from a position with random legal marks of both players.

- *Why:* production has no search to rescue the network, so the network must have met weak and unusual play in training to punish it. Self-play against itself only shows the positions its own good play leads to (see the 146 to 230 session above). Recording only its own moves keeps the training free of any other player's choices. Partly filled starting boards would put it in disorganized positions directly; the evaluation of the network alone (decision 12) decides whether they are worth it.
- *Alternatives:* more final noise (weakens every game); a share of random moves by the network itself (less like an opponent's mistakes).

**Score margin (2026-12-10).** The score-margin target is the final point difference in points, with a Huber loss weighted 0.1 (`TrainConfig.margin_weight`; 1.0 at first, lowered on 2026-12-11).

- *Why:* normalized by the board's area, the target was about 0.08 for a 1-point win on 8x8, so its loss was about 0.001 against about 3.4 for the policy and 0.65 for the value: the head learned almost nothing, and the denser signal this decision counts on did not happen. Games on small boards end by 1 or 2 points with about a quarter of draws, so how much a game is won by says much more than who won.
- *Why 0.1:* weighted 1.0, the margin in points went with runs that got worse from the start (see "Full noise first": switching the margin loss off gave 91% and 93% instead of 44% and 78%). Weighted 0.1 it still trains the margin head, at about a fifth of the value loss's weight, without steering the shared trunk.

### 5. Curriculum over board size

Training starts on 8x8 to 10x10 and widens the size range in stages up to 16x16 (stages ending at 10, 12 and 16), while still mixing in smaller boards. A stage ends when the evaluation of the network alone (decision 12) stops showing improvement on its boards. Larger boards are not trained on: the evaluation measures them. If large boards lag clearly behind small ones, stages up to 20x20 are added, still on the laptop.

- *Why:* a 30x30 game has about 14 times the moves and cells of an 8x8 one, so a 30x30 self-play game costs about 200 times more. Small boards teach the local U tactics cheaply, and the convolutional network carries them over to larger boards: a network trained only up to 10x10 already beat the random player in 90% to 100% of 25x25 games without search.
- *Consequence:* only checkpoints from the final stage can be level candidates (see decision 7).

### 6. Runs survive Kaggle sessions

Every N iterations the run saves the network, the optimizer state, the replay buffer, the random states and the stage of the curriculum. A run started with a previous output as input resumes exactly. Checkpoints are kept, not overwritten, because the ladder needs them.

- *Promotion gate:* a candidate becomes the new best only if it wins more than 55% of an evaluation match against the current best (sides and board sizes balanced), about 200 games. Both sides play with the network alone and production's sampling settings, never with search: a gate that compared players with search kept promoting from iteration 146 to 230 while the network alone got worse. Without search the games are cheap, so the larger match costs less than the 40 searched games did. Self-play always uses the current best.

### 7. Elo ladder and level selection

A round-robin between the uniform random player (Elo 0) and every checkpoint from after the final curriculum stage, run separately for small (8-12), medium (13-20) and large (21-30) boards. Every player in the ladder plays with the network alone, without search, and with production's move-sampling settings for the level it is tried for: symmetry randomization, opening temperature, near-best band and temperature, as defined in `add-play-vs-ai`.

Each level gets a target Elo per bucket, about 200 apart (about a 75% win rate between neighbours), and a range of target plus or minus a margin (for example 60 Elo), so ranges never overlap. Very Hard's target sits around the best checkpoint's rating, so the levels are Very Hard, then Hard, Medium and Easy one gap lower each. As training continues the best checkpoint rises and Very Hard with it; the current (stage 0) network is expected to land at Hard. Then every candidate checkpoint is tried in each level's range, with its temperatures tuned per bucket until it lands inside the range on every bucket. Each level keeps up to a configured maximum of AIs (3 to start), preferring candidates far apart in training (different stages, or different runs) because they play less alike. A model belongs to one level only. The result is a level table and a report:

```json
{
  "medium": [
    { "model": "ckpt_0310.onnx", "settings": { "small": {...}, "medium": {...}, "large": {...} } },
    { "model": "ckpt_0355.onnx", "settings": { ... } },
    { "model": "run2_ckpt_0290.onnx", "settings": { ... } }
  ],
  "easy": [ ... ], "hard": [ ... ], "very_hard": [ ... ], "backup": "ckpt_0120.onnx"
}
```

More AIs can come from extra training runs started with a different random seed. Each run costs Kaggle quota again, so the first version uses checkpoints of one run and adds runs only if the quota allows.

- *Why:* checkpoint strength grows unevenly and depends on board size, so evenly spaced checkpoints would not give even levels. Randomness changes strength, so the ladder must measure exactly what production plays. Several AIs per level, picked at random per game in production, add variety between games on top of the randomness inside a game; the shared range keeps the level's strength the same whichever AI plays.
- *Alternative:* one model weakened only by temperature. Rejected: high temperature makes obviously bad moves, while an earlier checkpoint is weaker in a more natural way.

**Preview ladder (2026-12-12).** The preview set in `backend/models/` (`preview470`, listed under every level and as the backup) has level settings that were written by hand, never measured. Because v5's policy is now sharp, those settings leave Medium almost as strong as Hard. Before the final-stage checkpoints exist, a ladder over stage-0 checkpoints of `runs/v5` (for example 10, 146, 280, 400 and 480) measures the Elo span and whether Easy and Medium can come from earlier checkpoints or higher temperatures. It is only for tuning the preview set and the settings grid. A full round robin grows with the square of the players, so the ladder can pair each checkpoint only with the next ones in training order (`pair_offsets`), and the Elo solver iterates until the ratings settle, with a virtual draw against the random player of 0.2 games: with the first version (2,000 rounds, one full draw) the ratings of a 24-link chain were about 120 Elo too low at the end. First result (16 players, dense): checkpoint strength dominates (about 400 Elo on small boards and 1000 on large ones between checkpoints 400 and 480), while the sampling settings move strength by 0 to 250 Elo, so levels need candidates every 10 iterations. The ratings of that dense run were computed with the first solver and are superseded. Second result (sparse ladder, 24 checkpoints, 2 settings): ratings rise steadily with the iteration, and the Elo scale of each bucket stretches differently with strength (checkpoint 480 is 2341 / 3725 / 5188 on small / medium / large), so one fixed Elo gap cannot fit one candidate on every bucket. Level spacing can therefore be relative: gap and margin as fractions of each bucket's best rating (`--relative`). The preview set uses a gap of 25% and a margin of 10%, from stage-0 checkpoints (`--preview`); the final levels use final-stage checkpoints and the same method. the final levels still need checkpoints from after the final curriculum stage. The ladder and level selection run through a command-line entry point (task 16.1), because `ladder.py` and `levels.py` have none.

**Noise at every level, and training stops after stage 1 (2026-12-13).** A manual test found the first preview levels too easy and mechanical: a greedy setting (band near 1, temperature 0) always plays the top move after the opening. The final levels SHALL all be sampled with noise, Very Hard included, even if that makes them a little less hard, because noise gives human-feeling, varied play that can surprise users. The noise is limited to the network's best options, so no level plays wild moves: after the opening a move is played only if its probability is at least a minimum share of the best move's (band of at least 0.4), and the opening is sampled at a temperature of at most 1 (0.7 to 1.0). The ladder grid therefore holds only noisy settings inside that limit, and the strongest of them is the one that sets Very Hard's target; the level table refuses any setting below the minimum band (`--min-band`, default 0.4). Training also stops after the stage 1 session (boards up to 12x12): larger boards are not trained on, the final set is built from stage 1 checkpoints with `--preview`, and the design's stage-2 cap is not reached.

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
- **Spike 2 (throughput): dropped (2026-12-10).** It was to measure self-play games per hour on a Kaggle T4 for the large-board stages. The curriculum now stops at 16x16 and runs on the laptop, so there is nothing for it to size.

**Spike 1 results (2026-12-10).** Random-weight networks were exported with the `torch.export`-based ONNX exporter (opset from PyTorch 2.15, dynamic `B`, `H`, `W`) and run with ONNX Runtime 1.32, 1 intra-op and 1 inter-op thread, inside the backend image under `docker run --cpus 0.25 --memory 512m` (CFS quota, as on Container Apps). Times are the median and the worst of 15 runs after warm-up; the worst runs are the CPU quota's 100 ms throttling period, not the model.

| Network | Parameters | File | 8x8 (B=1 / B=3) | 15x15 (B=1 / B=3) | 30x30 (B=1 / B=3) |
|---|---|---|---|---|---|
| 6 blocks x 32 channels | 127k | 0.57 MB | <1 / <1 ms (max 1) | 1 / 1 ms (max 2) | 2 / 5 ms (max 82) |
| 10 blocks x 64 channels | 771k | about 3 MB | 1 / 2 ms (max 79) | 2 / 8 ms (max 84) | 10 / 107 ms (max 184) |

Memory (resident set of one process with the backend app imported): Python 17 MiB, with the app 53 MiB, with ONNX Runtime 84 MiB. With the 6x32 network: 94 MiB with one model, 114 MiB with 10 models loaded and run (about 1.6 MiB per extra model). With the 10x64 network: 150 MiB with 10 models (about 5 MiB each).

Decisions: the network stays at the starting size, **6 blocks of 32 channels**, since inference is about 500 times under the 1 s limit; inference does not limit the size, so a larger network (10x64 fits as well) is only worth it if self-play can afford it and the evaluation of the network alone shows a gain. The **maximum is 3 AIs per level**: the 10 models (3 levels x 3 AIs plus the backup) use about 20 MiB on top of the app, far inside 0.5 GiB, so all of them load at startup and no load-on-first-use is needed.

### 11. Tests and CI

TDD applies to the pipeline code: engine, encoding, search, gate, ladder, export and manifest. Neural network training itself cannot be test-driven, so tests check deterministic parts (with fixed seeds) and small end-to-end runs (a few iterations on 8x8 complete and produce a valid checkpoint). CI runs the `training/` tests with CPU-only PyTorch.

### 12. Evaluation of the network alone

Every 10 iterations the trained network plays, alone and with production's sampling settings, against fixed opponents: the uniform random player and frozen checkpoints chosen when the run starts or a stage begins. It plays at least 100 games per size bucket (small, medium and large, including rectangular boards), half of them moving first. The results, as share of points per opponent and bucket, go into the run's progress log. This replaces the earlier tracking against the random player alone.

- *Why:* the network alone is what production plays, and nothing else in training measured it. On 2026-12-10 three measurements misled: a 40-game gate with noisy players promoted by luck, 8-game tracking against the random player saturated near 100% and swung by luck, and a noise-free check repeated the same 8 games. Fixed opponents and enough games make results comparable across a run, and large boards are measured even though they are not trained on.
- *Alternatives:* the gate's result alone (relative to a moving best, so it cannot show regressions against weak play); the random player alone (saturates early).

## Risks / Trade-offs

- [Self-play from scratch starts slowly; the first useful model may take more of the quota than planned] → score-margin head, small boards first (curriculum capped at 16x16), Gumbel search with few simulations; the evaluation of the network alone shows when a stage stops improving.
- [Large-board strength may stay weak because training stops at 16x16] → the evaluation of the network alone measures large boards throughout the run; if they lag clearly, add stages up to 20x20; if they stay weak, `add-play-vs-ai` can restrict vs-AI board sizes in a later change.
- [Self-play narrows: the network beats itself but handles unusual play worse] → games against the opponent pool (decision 4), and the evaluation of the network alone against fixed opponents catches it.
- [Strength gaps too small for four levels] → temperature can widen gaps; if the ladder spans less than about 600 Elo (three gaps of 200), Easy uses the earliest post-curriculum checkpoint with a higher temperature.
- [The tensor engine drifts from the server's rules] → shared test-case files run against both; a rule change in the backend requires adding cases.
- [Kaggle quota or terms change] → the pipeline also runs on the laptop's CPU, only slower; nothing depends on Kaggle beyond compute.
- [The CI job slows down because of PyTorch] → CPU-only wheels, small tests, and a dependency cache.
- [Model files in the backend image make the build and cold start slower] → each model is about 0.5 MB; ONNX Runtime adds about 28 MB.

## Migration Plan

No production change. The pipeline's output (the ONNX models of every level and the backup, their manifests and READMEs, the level table and the ladder report) is handed to `add-play-vs-ai`, which copies them into the backend image. A new model set replaces the old one by a normal deployment; rolling back means redeploying the previous commit.

## Open Questions

- ~~Final network size~~: closed by spike 1, 6 blocks x 32 channels (see decision 10).
- ~~Number of AIs per level that fits in memory~~: closed by spike 1, a maximum of 3 per level (see decision 10).
- Simulation count: 16, unless the evaluation of the network alone shows a gain from more.
- Stage lengths, the share of opponent-pool games and whether partly filled starting boards help: set by the evaluation of the network alone.
- Exact Elo gap, range margin and temperatures: set by the ladder.

## Implementation state and handover (2026-12-10)

Written so a new session can continue without the conversation that produced it.

### Repository state

- `training/`, the shared rule cases in `backend/tests/games/`, the workflow, `CLAUDE.md` and `docs/DEPLOYMENT.md` changes are committed on `features/add-play-vs-ai` (2026-12-11), before the implementation of `add-play-vs-ai`.
- `training/` tests: 216 pass after section 15 (`cd training && uv run python -m pytest -q`, about 2 minutes). Never `uv run pytest`: Windows App Control blocks the generated launcher. Backend tests: 571 pass (`cd backend && ./.venv/Scripts/python.exe -m pytest -q`).
- Tasks 1.1 to 11.6 are implemented. Since section 11, `tracking.py` and `gate.SearchPlayer` no longer exist, so `runs/main/state.pt` (which pickles `TrackingConfig`) cannot be resumed; its checkpoints still load as evaluation opponents.
- Measured cost on the laptop with the 6x32 network (random weights, beside a running training session): a 200-game gate takes about 10 s on stage 0 and 20 s on the 16x16 stage; one evaluation against the random player and three checkpoints takes about 7 to 8 minutes (large bucket about 90 s per network opponent), so about 45 s per iteration at `every=10`.

### Code map (`training/ugato_training/`)

| Module | What it holds |
|---|---|
| `engine.py` | `Games`: batched tensor game state (`owner`, `disabled`, `on_board`, `scores`, `current`, `pending_cell`, `pending`, `done`); `new`, `from_position`, `cat`, `select`; `legal_marks`, `mark(cells, active)`, `choose(index, active)`, `winners`, `board_size`, `cell_index` |
| `encoding.py` | `encode_games` (24 planes), `PLANES`, `FORMAT_VERSION = 1`, `EMPTY_PLANE = 10`, `ON_BOARD_PLANE = 12` |
| `symmetry.py` | `symmetries(h, w)`, `transform_planes`, `transform_policy`, `policy_back` |
| `network.py` | `NetworkConfig(blocks=6, channels=32, head_hidden=64)`, `Network` (policy, value, score-margin heads, masked by plane 12), `evaluate(planes) -> (logits, value)`, `search_evaluate(planes) -> (logits, value, margin)`, `parameter_count`, `exported_parameter_count` |
| `search.py` | `SearchConfig(simulations=16, considered=8, c_visit=50, c_scale=1.0, rescale_q=False, final_noise=0.0, score_weight=0.5, score_scale=2.0)`; an evaluator's optional third output is the score margin, `gumbel_search(games, evaluator, config, generator) -> SearchResult(policy, choice_policy, action, root_visits)`; one Python tree per game, positions batched across games |
| `selfplay.py` | `SelfPlayConfig(search, final_noise=0.0, early_final_noise=1.0, early_iterations=0, opening_moves=8, opening_temperature=1.0, pool_share=0.25, pool=("random", "checkpoint", "noisy"), random_start_share=0.0, random_start_fill=0.2, player="latest", policy_target="chosen")`, `Example(planes, policy, has_policy, value, margin, mover, final_scores)` (margin in points), `PoolGame(opponent, seat)`, `pool_games(count, config, generator, player)`, `SearchPlayer`, `play_games(evaluator, sizes, config, generator, opponents=None)`: only the trained network's turns are recorded |
| `buffer.py` | `ReplayBuffer(capacity)`: compact `StoredExample` (13 cell planes as int16 bits, 11 constants, float16 policy); `sample(count, generator)` applies a random symmetry |
| `learner.py` | `TrainConfig(learning_rate=1e-3, weight_decay=1e-4, batch_size=256, margin_weight=0.1, learning_rate_drops=())`, `learning_rate_at(iteration)`, `collate`, `losses` (masked policy cross-entropy, value cross-entropy, margin Huber loss with delta 1), `train_step` |
| `gate.py` | `GateConfig(games=200, threshold=0.55, sizes, sampling=SamplingSettings(opening_moves=3, opening_temperature=1.0))`, `match_schedule(sizes, games)`, `play_out(candidate, best, schedule) -> (games, candidate_seat)`, `match_points`, `play_match`, `Gate.decide` |
| `curriculum.py` | `CurriculumConfig(max_sizes=(10, 12, 16), stage_iterations=None, new_share=0.5)`, `sample_sizes` (width from the stage's range, height 8..width), `evaluation_sizes(stage) = [(8, 8), (8, M), (M, M)]` (the gate's boards), `is_final`, `stage_over` |
| `evaluation.py` | `EvaluationConfig(every=10, games=100, small, medium, large, checkpoints=(), sampling)`, `load_opponents`, `evaluate(network, config, opponents, seed)`: network alone vs the random player and frozen checkpoints, per bucket; `score_share` |
| `run.py` | `RunConfig(network, selfplay, train, games_per_iteration=64, train_steps_per_iteration=60, buffer_examples=50_000, save_every=10, gate=GateConfig(games=0), curriculum, evaluation, seed=0, device="cpu")`; `Run.start`, `Run.resume` (fills settings added since a run was saved, at any depth, with `_with_new_settings`; settings that were saved keep their saved values), `run(iterations, deadline)`, `iterate` (self-play with the latest network and the pool, train `network` at the iteration's learning rate, gate with both networks alone unless it has no games (then every network becomes the best), log, evaluation when due, save, stage check), `advance_stage`, `save` (`checkpoints/ckpt_NNNNN.pt` with `network_config`, `network`, `stage`, `final_stage`; `state.pt` written through a `.partial` file), progress log `progress.jsonl` |
| `train.py` | CLI: `--output`, `--resume-from`, `--config` (a new run's settings, or the changed settings of a resumed one), `--iterations`, `--max-hours`, `--device`, `--next-stage` (resumed runs only) |
| `elo.py`, `ladder.py`, `levels.py` | Elo per bucket (MM algorithm, random player at 0), `RandomPlayer`, `ModelPlayer(evaluator, settings_by_bucket, generator)` (network alone with production sampling, marks batched with one network call per board size, a random symmetry per evaluation, each game's random choices from its own seed so a batch plays as each game alone, choose phase by value), `run_ladder`, level selection and table |
| `sampling.py` | `SamplingSettings(opening_moves=0, opening_temperature=1.0, band=1.0, temperature=0.0)`, `sample_move`, `band_moves` |
| `export.py`, `model_readme.md` | ONNX export with checks, manifest, generated README, `--tiny` test models |

A `Player` is `Callable[[Games], Tensor]` (`gate.py`): for every game of the batch, the cell to mark (in the batch's layout) or the candidate to choose. `RandomPlayer`, `ModelPlayer` and `selfplay.SearchPlayer(evaluator, config, generator)` all follow it, so `play_out` plays any pair of them, and any of them can be a self-play pool opponent.

### The run on the laptop

- `training/runs/main` (git-ignored) holds the only real run: random weights at iteration 0, curriculum stage 0 (boards 8x8 to 10x10) the whole time, 16 simulations. Sessions: iterations 1 to 146 with the published full final noise; 146 to 230 with final noise 0 in self-play (it narrowed, see decision 4); from 230 with self-play final noise 0.25. A session started at 22:46 on 2026-12-10 with `--max-hours 3` was still running at iteration 261; it stops by itself around 01:45 and saves.
- Checkpoints every 10 iterations from `ckpt_00010.pt`, plus `ckpt_00146.pt`. They are the intended frozen opponents for the evaluation (task 11.1): `ckpt_00010.pt` (weak), `ckpt_00146.pt` (end of the noisy phase), and a later one.
- Its `state.pt` keeps the old curriculum (`max_sizes` up to 30) and the old gate, because saved settings are not replaced on resume. After section 11, start a new run from scratch (for example `runs/v2`) rather than resuming `runs/main`, and use `runs/main` checkpoints only as evaluation opponents.
- `training/runs/sims` (153 MB, git-ignored) holds three unfinished branches of a simulation comparison stopped for lack of memory. It has no results and can be deleted.
- `training/runs/v2` (git-ignored) started at 02:04 on 2026-12-11 with section 13's settings. It promoted 7 times up to iteration 23 and never after; from iteration 20 its evaluation against `runs/main`'s checkpoints 10, 146 and 280 stayed flat at about 50%. The computer shut down during iteration 125; the last save is iteration 120. Section 14 replaces it: start a new run (`runs/v3`) instead of resuming it. The check runs of section 14 are `training/runs/ablation/rescale_seed0` and `rescale_seed1`.
- Later the same day: `runs/v3` (rescaling on) stayed flat and was stopped at iteration 47. `runs/v2` was resumed from 120 with the latest network playing (flat to 168), then from 160 with chosen-move targets (best evaluation yet by 180, then flat with mostly drawn self-play; stopped at 236). `runs/v4` (`v4.json`: sampled openings, no final noise, bigger buffer, no gate, from `v2`'s 230) was still drawing and was stopped at 246. `runs/v5` (`v5.json`: `c_scale` 1.0, score utility, learning-rate drops, from `v4`'s 240) broke the plateau (decision 4, "A search that improves on its network"); it is the run to continue for task 12.1.
- Logs: `training/runs/main.log` (printed lines) and `training/runs/main/progress.jsonl` (one JSON line per iteration).

### Measurements of 2026-12-10

All with checkpoints of `runs/main`, 16 simulations where search is used, sides balanced.

Against the uniform random player, small boards (8x8, 8x10, 10x10), 60 games, share of points:

| Checkpoint | Network alone | With search (final noise 0) |
|---|---|---|
| 146 | 92% | 96% |
| 190 | 84% | 97% |
| 220 | 72% | 91% |

Network alone against the random player on larger boards (wins): checkpoint 146: 95% on 16x16, 90% on 25x25; checkpoint 220: 65% on 16x16, 60% on 25x25.

Between checkpoints, with search and final noise 0, 120 distinct games each: 146 vs 10: 72%; 146 vs 50: 63%; 146 vs 100: 68% (about +/-6%).

Value targets were checked on 2,668 self-play positions: all match the final scores, and every position is encoded from the mover's view. The network picks the real winner in 85% of positions in the last fifth of a game, about as well as "whoever leads on points wins". Games on 8x8 to 10x10 end with 1 to 3 points per player and about 26% draws.

How these were measured: one-off scripts (not kept) that load a checkpoint (`torch.load(path, weights_only=False)`, then `Network(state["network_config"])` and `load_state_dict(state["network"])`), build players (`ModelPlayer(network.evaluate, dict.fromkeys(BUCKETS, SamplingSettings()), generator)`, `SearchPlayer(network, SearchConfig(), generator)`, `RandomPlayer(generator)`), and call `play_out(a, b, match_schedule(sizes, games))` then `match_points`. Run them from `training/` with `PYTHONPATH=. uv run python <script>`.

Pitfalls met:

- Two fully deterministic players replay the same game for each board size and side: a "noise-free" check of 80 games was really 8 games. Every match needs a source of variety: the search's considered actions (search players), random symmetries and opening sampling (`SamplingSettings.opening_moves` with `opening_temperature` 1) for networks alone, or a random opponent. Count distinct final boards to check it.
- 8 games per bucket swing by tens of points by luck; 60 games are about +/-8%, 120 about +/-6%, 200 about +/-5%.
- The random player saturates: a network winning 95% of games against it says little about further progress.
- Claude Code stops background commands when the machine runs low on memory while the session is idle; three training processes at once were stopped that way. Run one training process at a time.

### Conflict outside this change

`add-play-vs-ai` still has task 6.3 "Hard lookahead" (Hard checks its top cells with the value head), a search at play time. The owner's decision of 2026-12-10 rules it out; that change needs its own revision.
