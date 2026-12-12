# $name

## Overview

An opponent model for Ugato, the game where players mark cells and score
5-cell U shapes. Given a position, it scores every cell as a move and
estimates who will win.$overview_level It was exported from checkpoint
`$checkpoint` of the training pipeline (`training/` in the repository) and
follows `ai-model-format` version $format_version.

## Architecture

A fully convolutional residual network:

```
board [B, 24, H, W]
  -> 3x3 convolution to $channels channels, batch norm, ReLU
  -> $blocks_text (two 3x3 convolutions of $channels channels each, batch norm, ReLU)
  -> policy head: 1x1 convolution to 1 channel           -> policy_logits [B, H * W]
  -> mean and max pooling over the board, [B, $pooled]
       -> value head: $head_hidden hidden units, ReLU, 6 outputs, softmax -> value [B, 6]
       -> score-margin head: $head_hidden hidden units, ReLU, 5 outputs (removed at export)
```

The trunk has $blocks_text of $channels channels with 3x3 kernels. Every
layer is multiplied by the on-board plane, so a board padded into a larger
batch gives the same outputs as alone. The score-margin head is used only as
a training signal and is removed at export.

Total parameters: **$parameters** (the exported network, without the score-margin head).

## Input

One input, `board`: float32 `[B, 24, H, W]`, where `B` is the number of
positions, and `H` and `W` the board's height and width ($min_size to $max_size). All three
are dynamic. Planes are seen by the player about to move: seat 0 is that
player, seat 1 the next in turn order, and so on; unused seats are all 0.

| Plane | Name | Meaning | Values |
|---|---|---|---|
$plane_rows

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

$training

## Evaluation

Elo per board-size bucket (small 8-12, medium 13-20, large 21-30), measured by
a round robin anchored on a uniformly random player at 0, with each player
sampling its moves as production does:

| Bucket | Elo |
|---|---|
$elo_rows

$level_section

## Limitations

$limitations

## Usage

```python
import numpy as np
import onnxruntime as ort

options = ort.SessionOptions()
options.intra_op_num_threads = 1
session = ort.InferenceSession("$name.onnx", options)
board = np.zeros((1, 24, 8, 8), dtype=np.float32)  # encode a position here
board[:, 10] = 1  # empty cells
board[:, 12] = 1  # on the board
board[:, 13:15] = 1  # seats 0 and 1 present
policy_logits, value = session.run(None, {"board": board})
row, col = divmod(int(policy_logits[0].argmax()), 8)  # mask taken cells first
```

## Versioning

- formatVersion: $format_version
- Checkpoint: $checkpoint
- Training commit: $commit

A program that runs models refuses a model whose `formatVersion` or plane
list it does not support. The version changes whenever the planes, their
order, their normalization or the outputs change.
