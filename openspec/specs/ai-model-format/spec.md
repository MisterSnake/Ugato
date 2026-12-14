# ai-model-format Specification

## Purpose

Defines the contract between a trained opponent model and any program that runs it: the model file, its input encoding, its outputs, the manifest that describes them and the README that explains the model, so the training pipeline and the backend always read a game the same way.

## Requirements

### Requirement: Model files
Each model SHALL be delivered as an ONNX file `<model>.onnx` with a JSON manifest `<model>.json` and a README `<model>.README.md` next to it. A model SHALL take one input named `board` and give two outputs named `policy_logits` and `value`.

#### Scenario: Files of a model
- **WHEN** a model named `hard` is exported
- **THEN** the files `hard.onnx`, `hard.json` and `hard.README.md` exist, and the ONNX model has the input `board` and the outputs `policy_logits` and `value`

### Requirement: Model README sections
Each model's README SHALL be written in English and SHALL have these sections: Overview, Architecture, Input, Outputs, Design decisions, Training, Evaluation, Limitations, Usage and Versioning, as the scenarios describe.

#### Scenario: Architecture section
- **WHEN** the README of an exported model is read
- **THEN** its Architecture section describes the trunk (residual blocks, channels, kernel size), each head the model has and the one removed at export, and the total parameter count, with a layer diagram

#### Scenario: Input and Outputs sections
- **WHEN** the README of an exported model is read
- **THEN** its Input section lists the 24 planes in order with their meaning and normalization, and its Outputs section describes `policy_logits` and `value` with their shapes and how to read them

#### Scenario: Design decisions section
- **WHEN** the README of an exported model is read
- **THEN** its Design decisions section explains, with the reason for each, why the network is fully convolutional, why positions are encoded from the mover's view, why the value has one entry per seat plus a draw, why the policy is not masked, and why the score-margin head is used only in training

#### Scenario: Training section
- **WHEN** the README of an exported model is read
- **THEN** its Training section states the training method, the number of search simulations per move, the curriculum stages with their board sizes, the number of self-play games and iterations, the checkpoint the model comes from, and the hardware used

#### Scenario: Evaluation and Limitations sections
- **WHEN** the README of an exported model is read
- **THEN** its Evaluation section gives the model's Elo rating per board-size bucket and, when it is a difficulty level, the level and its sampling settings per bucket; and its Limitations section states known weaknesses, such as weaker play on large boards if the ratings show it, and that it was trained for 1 vs 1 only

#### Scenario: Usage and Versioning sections
- **WHEN** the README of an exported model is read
- **THEN** its Usage section shows how to load the model with ONNX Runtime and evaluate one position, and its Versioning section states the `formatVersion`, the checkpoint id and the training commit

### Requirement: README matches the model
Each model's README SHALL be generated at export from the same data as the manifest and the exported network. Its parameter count, input planes, output shapes, Elo ratings, checkpoint id, training commit and `formatVersion` SHALL match the model and its manifest. An export whose README does not match SHALL be rejected.

#### Scenario: Facts agree
- **WHEN** a model is exported
- **THEN** the parameter count in its README equals the exported network's, and its Elo ratings, checkpoint id, training commit and `formatVersion` equal the manifest's

#### Scenario: README missing or out of date
- **WHEN** an export produces no README, or a README whose facts differ from the manifest
- **THEN** the export is rejected and no model file is produced

### Requirement: Input tensor shape
The `board` input SHALL be a float32 tensor of shape `[B, 24, H, W]`, where `B` is the number of positions evaluated at once and `H` and `W` are the board's height and width. `B`, `H` and `W` SHALL be dynamic, so one model accepts any batch size and any board from 8x8 to 30x30.

#### Scenario: Different board sizes
- **WHEN** the same model is given an 8x8 board and a 30x12 board
- **THEN** it accepts both and returns outputs sized for each board

#### Scenario: Several positions at once
- **WHEN** the model is given a batch of 3 positions of the same board size
- **THEN** it returns 3 policy rows and 3 value rows, in the same order

### Requirement: Positions encoded from the mover's view
The input SHALL describe the position from the view of the player about to move: seat 0 is that player, seat 1 the next one in turn order, and so on up to seat 4. Seats beyond the number of players SHALL be empty, with their presence plane at 0.

#### Scenario: Same position, other mover
- **GIVEN** a 1 vs 1 position where Ana owns cell (2, 3)
- **WHEN** it is encoded with Ana to move, and again with her opponent to move
- **THEN** cell (2, 3) is set in seat 0's live plane the first time and in seat 1's live plane the second time

#### Scenario: Unused seats in 1 vs 1
- **WHEN** a 1 vs 1 position is encoded
- **THEN** the planes of seats 2, 3 and 4 are all 0, including their presence planes

### Requirement: Input planes
The 24 planes SHALL be, in order: live (not disabled) cells of seats 0 to 4 (planes 0-4); disabled cells of seats 0 to 4 (5-9); empty cells (10); cells of players who left (11); the on-board mask (12); seat 0 to 4 present (13-17); seat 0 to 4 score as `score * 5 / (H * W)` (18-22); and the fill ratio, non-empty cells over `H * W` (23). Planes 13-23 are constant over the board.

#### Scenario: Cell planes
- **GIVEN** a position where the mover owns a live cell at (0, 0), the opponent owns a disabled cell at (0, 1) and (0, 2) is empty
- **WHEN** it is encoded
- **THEN** plane 0 is 1 at (0, 0), plane 6 is 1 at (0, 1), plane 10 is 1 at (0, 2), and every other cell plane is 0 at those cells

#### Scenario: Constant planes
- **GIVEN** an 8x8 position where the mover has 2 points, the opponent 1, and 20 cells are not empty
- **WHEN** it is encoded
- **THEN** plane 18 is 10/64 everywhere, plane 19 is 5/64 everywhere, plane 23 is 20/64 everywhere, planes 13 and 14 are 1 and planes 15-17 are 0

#### Scenario: A player who left
- **GIVEN** a position with three players where one has left
- **WHEN** it is encoded
- **THEN** that player's cells are set in plane 11 and in none of planes 0-9, and that player's presence plane is 0

#### Scenario: Board mask at inference
- **WHEN** a position is encoded for a single board, without padding
- **THEN** plane 12 is 1 everywhere

### Requirement: Policy output
`policy_logits` SHALL be a float32 tensor of shape `[B, H * W]` with one raw score per cell, in row-major order: the cell at `(row, col)` has index `row * W + col`. The scores SHALL NOT be masked; the program running the model SHALL ignore cells that are not empty.

#### Scenario: Index of a cell
- **GIVEN** a 10x8 board (W 10, H 8)
- **WHEN** the policy is read for cell (2, 3)
- **THEN** its score is at index 23

### Requirement: Value output
`value` SHALL be a float32 tensor of shape `[B, 6]` whose entries are probabilities summing to 1: the probability that seat 0, 1, 2, 3 or 4 wins, then the probability of a draw.

#### Scenario: Value entries
- **WHEN** the model evaluates any position
- **THEN** each value row has 6 entries between 0 and 1 that add up to 1 within a small tolerance

### Requirement: Manifest contents
The manifest SHALL state the format version (`formatVersion`), the input name and its plane names in order, the output names, the maximum number of seats, the board sizes the model accepts, its Elo rating per board-size bucket, its checkpoint id and the commit of the training code.

#### Scenario: Manifest of an exported model
- **WHEN** a model is exported
- **THEN** its manifest has `formatVersion`, `input` with `name` "board" and 24 plane names, `outputs` with `policy` "policy_logits" and `value` "value", `maxSeats` 5, `boardSizes` with `min` 8 and `max` 30, `elo` for small, medium and large, `checkpoint` and `trainingCommit`

### Requirement: Format version
`formatVersion` SHALL change whenever the input planes, their order, their normalization or the outputs change. A program running models SHALL refuse a model whose format version or plane list it does not support.

#### Scenario: Unsupported version
- **GIVEN** a program that supports format version 1
- **WHEN** it loads a model whose manifest says `formatVersion` 2
- **THEN** it refuses that model

#### Scenario: Unexpected plane list
- **GIVEN** a program that supports format version 1
- **WHEN** it loads a model whose manifest says version 1 but lists planes in a different order
- **THEN** it refuses that model

### Requirement: Shared encoding fixtures
The encoding SHALL be pinned by fixture files, each a game position with its expected input tensor. Every program that encodes positions for a model SHALL pass every fixture, and the fixtures used by the training pipeline and by the backend SHALL be identical.

#### Scenario: An encoder disagrees
- **GIVEN** an encoder that sets one plane differently from a fixture's expected tensor
- **WHEN** its test suite runs
- **THEN** the suite fails

#### Scenario: Fixture copies drift
- **GIVEN** the backend's copy of the fixtures differs from the training pipeline's
- **WHEN** the test suites run
- **THEN** a test fails
