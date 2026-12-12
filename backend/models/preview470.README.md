# preview470

## Overview

An opponent model for Ugato, the game where players mark cells and score
5-cell U shapes. Given a position, it scores every cell as a move and
estimates who will win. It was exported from checkpoint
`ckpt_00470` of the training pipeline (`training/` in the repository) and
follows `ai-model-format` version 1.

## Architecture

A fully convolutional residual network:

```
board [B, 24, H, W]
  -> 3x3 convolution to 32 channels, batch norm, ReLU
  -> 6 residual blocks (two 3x3 convolutions of 32 channels each, batch norm, ReLU)
  -> policy head: 1x1 convolution to 1 channel           -> policy_logits [B, H * W]
  -> mean and max pooling over the board, [B, 64]
       -> value head: 64 hidden units, ReLU, 6 outputs, softmax -> value [B, 6]
       -> score-margin head: 64 hidden units, ReLU, 5 outputs (removed at export)
```

The trunk has 6 residual blocks of 32 channels with 3x3 kernels. Every
layer is multiplied by the on-board plane, so a board padded into a larger
batch gives the same outputs as alone. The score-margin head is used only as
a training signal and is removed at export.

Total parameters: **122,919** (the exported network, without the score-margin head).

## Input

One input, `board`: float32 `[B, 24, H, W]`, where `B` is the number of
positions, and `H` and `W` the board's height and width (8 to 30). All three
are dynamic. Planes are seen by the player about to move: seat 0 is that
player, seat 1 the next in turn order, and so on; unused seats are all 0.

| Plane | Name | Meaning | Values |
|---|---|---|---|
| 0 | `live_0` | live (not disabled) cells of seat 0 (the mover) | 0 or 1 |
| 1 | `live_1` | live (not disabled) cells of seat 1 (next to move) | 0 or 1 |
| 2 | `live_2` | live (not disabled) cells of seat 2 | 0 or 1 |
| 3 | `live_3` | live (not disabled) cells of seat 3 | 0 or 1 |
| 4 | `live_4` | live (not disabled) cells of seat 4 | 0 or 1 |
| 5 | `disabled_0` | disabled cells of seat 0 (the mover) | 0 or 1 |
| 6 | `disabled_1` | disabled cells of seat 1 (next to move) | 0 or 1 |
| 7 | `disabled_2` | disabled cells of seat 2 | 0 or 1 |
| 8 | `disabled_3` | disabled cells of seat 3 | 0 or 1 |
| 9 | `disabled_4` | disabled cells of seat 4 | 0 or 1 |
| 10 | `empty` | empty cells | 0 or 1 |
| 11 | `left` | cells of players who left, live or disabled | 0 or 1 |
| 12 | `on_board` | on the board: 1, padding: 0 (all 1 for one board) | 0 or 1 |
| 13 | `present_0` | seat 0 (the mover) is in the game, constant | 0 or 1 |
| 14 | `present_1` | seat 1 (next to move) is in the game, constant | 0 or 1 |
| 15 | `present_2` | seat 2 is in the game, constant | 0 or 1 |
| 16 | `present_3` | seat 3 is in the game, constant | 0 or 1 |
| 17 | `present_4` | seat 4 is in the game, constant | 0 or 1 |
| 18 | `score_0` | score of seat 0 (the mover), constant | score * 5 / (H * W) |
| 19 | `score_1` | score of seat 1 (next to move), constant | score * 5 / (H * W) |
| 20 | `score_2` | score of seat 2, constant | score * 5 / (H * W) |
| 21 | `score_3` | score of seat 3, constant | score * 5 / (H * W) |
| 22 | `score_4` | score of seat 4, constant | score * 5 / (H * W) |
| 23 | `fill_ratio` | cells not empty over all cells, constant | 0 to 1 |

## Outputs

| Name | Shape | Meaning |
|---|---|---|
| `policy_logits` | `[B, H * W]` | a raw score per cell, row-major: cell `(row, col)` is at `row * W + col`. Not masked: ignore the cells that are not empty, then take a softmax |
| `value` | `[B, 6]` | probabilities that add up to 1: seat 0 to 4 wins, then a draw. In 1 vs 1 only seat 0, seat 1 and the draw matter |

## Design decisions

- **Fully convolutional, with global pooling.** Convolutions and pooling work
  on any board size, so one model plays every board from 8x8 to 30x30, and a U
  fits in a 3x3 window, so local patterns are easy to learn.
- **Positions are seen by the mover.** Seat 0 is always the player about to
  move, so the model learns one point of view instead of one per player and
  the same weights play either side.
- **The value has one entry per seat plus a draw.** One entry per seat keeps
  the same shapes valid for 2 to 5 players, so later multiplayer training can
  start from this model.
- **The policy is not masked.** Masking, board symmetries, temperatures and the
  near-best band are the caller's choices (difficulty and randomness), testable
  without a model and changeable without retraining.
- **The score-margin head is used only in training.** Points are scored during
  the game, so predicting the final score margin gives a much denser learning
  signal than the result alone; the program that plays does not need it.

## Training

Trained by self-play from random weights with the pipeline in `training/`
(Gumbel search as a training-only teacher, 1 vs 1 games), and exported from
checkpoint `ckpt_00470` of the main run. It is a checkpoint of a run that had
not finished, not a final model.

## Evaluation

Elo was not measured when this checkpoint was exported: the `elo` values in
`preview470.json` are the exporter's placeholder zeros, not ratings. The model
is not calibrated to any difficulty level; the levels that use it differ only
by their sampling settings in `levels.json`.

## Limitations

- Trained for 1 vs 1 only; the input and value shapes are ready for 5 seats.
- An intermediate checkpoint with no measured Elo; its strength is not known to match any level.

## Usage

```python
import numpy as np
import onnxruntime as ort

options = ort.SessionOptions()
options.intra_op_num_threads = 1
session = ort.InferenceSession("preview470.onnx", options)
board = np.zeros((1, 24, 8, 8), dtype=np.float32)  # encode a position here
board[:, 10] = 1  # empty cells
board[:, 12] = 1  # on the board
board[:, 13:15] = 1  # seats 0 and 1 present
policy_logits, value = session.run(None, {"board": board})
row, col = divmod(int(policy_logits[0].argmax()), 8)  # mask taken cells first
```

## Versioning

- formatVersion: 1
- Checkpoint: ckpt_00470
- Training commit: eff1dd5e91231683ae90e5e0df7b7c78222275bb

A program that runs models refuses a model whose `formatVersion` or plane
list it does not support. The version changes whenever the planes, their
order, their normalization or the outputs change.
