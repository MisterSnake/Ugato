# Ugato training

Offline training pipeline of the AI opponent. It trains a neural network by
self-play (Gumbel AlphaZero style) under the server's exact rules, keeps
checkpoints, and exports the chosen ones to ONNX for the backend. Nothing here
runs in Azure, and the backend never imports this folder.

## Layout

| Path | Contents |
|---|---|
| `ugato_training/engine.py` | the game rules as tensors, many games at once |
| `ugato_training/encoding.py` | the 24 input planes of `ai-model-format` |
| `ugato_training/symmetry.py` | policy indexes and board symmetries |
| `ugato_training/sampling.py` | the near-best band used by the ladder |
| `ugato_training/network.py` | the policy, value and score-margin network |
| `ugato_training/search.py` | Gumbel search |
| `ugato_training/selfplay.py` | self-play games and training examples |
| `ugato_training/learner.py` | the training step |
| `ugato_training/gate.py` | matches between players and the promotion gate |
| `ugato_training/evaluation.py` | the evaluation of the network alone against fixed opponents |
| `ugato_training/ladder.py` | players that sample as production does, and the Elo ladder |
| `ugato_training/curriculum.py` | the board-size curriculum |
| `ugato_training/run.py` | a run: iterations, checkpoints, save and resume |
| `ugato_training/train.py` | the command that starts or resumes a run |
| `tests/fixtures/rule_cases/` | copy of `backend/tests/games/rule_cases/` (must stay identical) |
| `tests/fixtures/encoding/`, `tests/fixtures/sampling/` | fixtures the backend copies |

## Local

Python 3.14 and [uv](https://docs.astral.sh/uv/). The lock pins CPU-only
PyTorch.

```bash
cd training
uv sync
uv run python -m pytest -q
```

Start a run. Every setting has a default; a JSON file can override any of
them, nested like `RunConfig` in `run.py`:

```bash
uv run python -m ugato_training.train --output runs/main --iterations 20
uv run python -m ugato_training.train --output runs/main --config my-settings.json --iterations 20
```

```json
{
  "games_per_iteration": 64,
  "selfplay": { "search": { "simulations": 16 } },
  "curriculum": { "max_sizes": [10, 12, 16], "stage_iterations": [40, 40] }
}
```

Continue it later, in place:

```bash
uv run python -m ugato_training.train --output runs/main --resume-from runs/main --iterations 20
```

A resumed run keeps its saved settings. To change some of them, give a JSON
file of just those with `--config`; the others keep their saved values. For
example, learning-rate drops (`train.learning_rate_drops`, pairs of iteration
and rate, none by default):

```json
{ "train": { "learning_rate_drops": [[290, 0.0003], [340, 0.0001]] } }
```

A run resumes from its last save. It saves every `save_every` iterations and
at the end of each command. `--max-hours` stops starting new iterations when
the next one would likely end after the budget.

On Windows, `train` and `ladder_cli` ask the system not to suspend while they
run (`keep_awake.py`), so the screen can turn off without Modern Standby pausing
the job. Nothing in the power settings changes, and the request ends with the
command. If a run still pauses, look for "entering Modern Standby" events (id
506) in the System log; the fallback is a screen timeout of "never" while
plugged in.

### Curriculum stages

Stages train on boards up to 10, 12 and 16, each later stage still playing
half of its games on the smaller sizes. Larger boards (up to 30x30) are not
trained on: the evaluation of the network alone measures them, and the
network carries what it learns on small boards over to them. If large boards
lag clearly behind small ones at the end of the 16x16 stage, add stages up to
20x20 with `max_sizes`. Only checkpoints of the final stage can be levels.

Without `stage_iterations` a stage never ends by itself: move a run on when
its stage looks done (the evaluation no longer improving):

```bash
uv run python -m ugato_training.train --output runs/main --resume-from runs/main --next-stage --max-hours 3
```

`--next-stage` needs `--resume-from` and refuses to go past the final stage.

### Self-play search and targets

Self-play picks each move with Gumbel search (16 simulations, 8 considered
moves) run by the latest trained network. The defaults are the settings that
ended a long plateau (design, decision 4, "A search that improves on its
network"):

- `selfplay.search.c_scale` 1.0: at 0.1 the search barely changed the
  network's choice, so it stopped being stronger than the network alone.
- `selfplay.search.score_weight` 0.5: a position's value for the search mixes
  in the predicted point margin, so moves of a drawn line still differ.
- `selfplay.policy_target` "chosen": the policy head learns the move the
  search chose (one-hot), not the search's whole improved policy.
- `selfplay.opening_moves` 8: each game's first 8 marks of the network are
  sampled from the improved policy, so games differ; the target stays the
  search's choice. After them, the move played is the search's choice
  (`selfplay.final_noise` 0).
- `buffer_examples` 50,000 and `train_steps_per_iteration` 60: each position is
  sampled about 3.5 times, so the value head does not memorize games.

Signs of trouble: a value loss falling toward 0.2 (self-play games have become
alike or mostly drawn) or a policy loss falling while the evaluation stays
flat (the search teaches nothing new).

### Self-play opponents

A share of each iteration's games (`selfplay.pool_share`, default 0.25) pits
the trained network, searching as usual, against an opponent from
`selfplay.pool`, picked with equal weight per game: `random` (the uniform
random player), `checkpoint` (an earlier checkpoint of the run, playing alone
with 3 sampled opening marks; the random player until the first is saved) and
`noisy` (the trained network searching with the published full final noise).
The network moves first in half of these games. Only its own moves become
examples, so no other player's choice is ever a training target.

As an option, a share of the games (`selfplay.random_start_share`, default 0)
starts from random legal marks of both players in turn, under the normal
rules, on `selfplay.random_start_fill` (default 0.2) of the board's cells.
Those marks are not examples. Whether a share above 0 helps is decided with
the evaluation of the network alone: compare a short run with 0.25 against
one with 0 from the same state.

### The gate

Off by default (`gate.games` 0): every trained network becomes the best, and
the evaluation of the network alone picks the checkpoint to export. With
`gate.games` above 0, each iteration the trained network plays the current
best, both alone (no search) with production's sampling and the first 3 marks
sampled at temperature 1 (`gate.sampling`), over the stage's smallest board,
its largest, and the rectangle between them, and becomes the best above 55%
of the points.

### Evaluation of the network alone

Production plays with the network alone, so this is the measure to watch.
Every `evaluation.every` iterations (default 10; 0 turns it off) the trained
network plays alone, with `evaluation.sampling` (3 sampled opening marks),
against fixed opponents: the uniform random player and the checkpoints listed
in `evaluation.checkpoints`, loaded when the run starts or resumes. It plays
`evaluation.games` games (default 100) per opponent and size bucket, half of
them moving first, on the squares and rectangles of `evaluation.small`,
`medium` and `large` (up to 30x30, beyond what is trained). The opponents are
part of the run's saved settings, so they stay the same for the whole run.
List them in the config of a new run:

```json
{ "evaluation": { "checkpoints": ["runs/main/checkpoints/ckpt_00010.pt", "runs/main/checkpoints/ckpt_00146.pt"] } }
```

The progress line is followed by one line per opponent, with the network's
share of the points scored in the games (Us completed):

```
  vs random: small 81%, medium 78%, large 74% of points
  vs ckpt_00146: small 61%, medium 58%, large 55% of points
```

and the JSON line gets an `evaluation` entry, `{opponent: {bucket: {games,
points, wins, draws, losses, score_share}}}`, where `points` counts 1 per win
and 0.5 per draw. A stage is done when the shares against the frozen
checkpoints stay flat for about 30 iterations; a large bucket that lags far
behind the small one is the sign to add stages up to 20x20. On the laptop,
with the default network, an evaluation against the random player and three
checkpoints takes about 7 to 8 minutes, mostly on the large boards; raise
`every` or lower `games` to spend less.

### What a run folder holds

- `state.pt`: everything needed to resume: settings, networks, optimizer,
  replay buffer, random states and curriculum stage. Overwritten at each save.
- `checkpoints/ckpt_<iteration>.pt`: the network at each save, tagged with its
  curriculum stage and whether that is the final stage. Never overwritten:
  the ladder rates them, and only final-stage checkpoints can be levels.
- `progress.jsonl`: one JSON line per iteration (stage, games, positions,
  buffer size, mean losses, gate score, whether it promoted, best iteration,
  duration, time, and the evaluation results when due), also printed as it
  runs. A resumed run appends to it. If a
  run stopped without saving, the iterations since its last save run again and
  appear twice; the later line is the one that counts.

## Elo ladder and levels

The ladder rates checkpoints on one Elo scale per board-size bucket (small,
medium, large), the random player at 0. Each checkpoint plays with each
sampling setting of a grid, as production would play it, so a player is a
(checkpoint, setting) pair.

```bash
uv run python -m ugato_training.ladder_cli --checkpoints runs/v5/checkpoints/ckpt_00300.pt \
    runs/v5/checkpoints/ckpt_00310.pt ... --output runs/ladder --config ladder.json
```

`ladder.json` holds `games_per_pair`, `pair_offsets`, `bucket_sizes` and `grid`
(the sampling settings, strongest first), all optional. Without `pair_offsets`
every pair plays, which grows with the square of the players; with
`"pair_offsets": [1, 2]` each checkpoint plays the next two in training order
(and its own other settings), which is enough to chain the ratings. It prints
the seconds of each pair and bucket, and writes `runs/ladder/ladder_report.json`.

Then pick the levels (Easy, Medium, Hard, Very Hard: Very Hard is centered on
the best checkpoint, each level `--gap` (200) Elo below the next, with a range
of `--margin` (60) each side) and export their models:

```bash
uv run python -m ugato_training.levels_cli --report runs/ladder/ladder_report.json --run v5 \
    --output runs/ladder --checkpoints-dir runs/v5/checkpoints --models-output ../backend/models
```

This writes `levels.json` and, for every model it names plus the backup,
`<run>_<checkpoint>.onnx`, `.json` and `.README.md`. A level with no
checkpoint in its range stays empty and the backup model plays it. `--gap` and
`--margin` are Elo by default; with `--relative` they are fractions of each
bucket's best rating (the Elo scale of a bucket stretches with strength by a
different amount on small and large boards, so a fixed Elo gap fits no single
checkpoint on all three). The preview set used
`--gap 0.25 --margin 0.10 --relative --preview`. Only
checkpoints from the final stage are candidates; `--preview` accepts any, for a
preview set that is not the final one.

Noise stays among the network's best options: `--min-band` (default 0.4) leaves
out every sampling setting of the ladder whose band is lower, so no AI plays a
move under 40% of the best move's probability; `--min-band 0` allows any. The
ladder grid should hold only settings above that limit, for example (opening
moves, opening temperature, band, temperature) of (2, 0.7, 0.7, 0.3),
(3, 0.7, 0.6, 0.5), (3, 0.8, 0.5, 0.7) and (3, 1.0, 0.4, 1.0).

## Kaggle

A free Kaggle notebook gives a GPU for sessions of about 12 hours (about 30
GPU hours a week). Each session continues the previous one.

**First session**

1. On <https://www.kaggle.com/code>, create a notebook. In the right panel,
   set **Accelerator** to **GPU T4 x2** (or P100) and turn **Internet** on
   (Kaggle asks for a verified phone number once). Keep the notebook private.
2. In a cell, get the code. Kaggle's own PyTorch has CUDA, so do not run
   `uv sync` there; a run needs only PyTorch and numpy, which Kaggle has
   (Python 3.12 or later).

   ```bash
   !git clone --depth 1 https://github.com/MisterSnake/Ugato.git
   %cd Ugato/training
   ```

3. Start the run, writing to `/kaggle/working` (the only folder Kaggle keeps):

   ```bash
   !python -m ugato_training.train --output /kaggle/working/run --device cuda --max-hours 11
   ```

4. Click **Save Version**, choose **Save & Run All (Commit)** and wait for the
   version to finish. Its **Output** holds `run/`.

**Next sessions**

1. Open the same notebook, click **Add Input**, and add the **Notebook
   Output Files** of the last finished version. It appears under
   `/kaggle/input/<notebook-name>/`.
2. Resume from it:

   ```bash
   !python -m ugato_training.train --output /kaggle/working/run \
       --resume-from /kaggle/input/<notebook-name>/run --device cuda --max-hours 11
   ```

   The previous output is copied into `/kaggle/working/run` first, because
   Kaggle inputs are read only.
3. **Save Version → Save & Run All (Commit)** again. Next time, remove the old
   input before adding the new one.

**Download checkpoints**: on the finished version's **Output** tab, download
`run/checkpoints/`, and `run/state.pt` to continue on the laptop with
`--resume-from`.
