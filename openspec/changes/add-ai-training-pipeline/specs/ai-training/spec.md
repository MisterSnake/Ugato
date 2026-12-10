# Spec Delta

## Purpose

Produces the neural network models that play against users, offline and at no cost: it trains them by self-play under the server's exact game rules, keeps and rates checkpoints, and picks the Easy, Medium and Hard models.

## ADDED Requirements

### Requirement: Training runs outside production
The training pipeline SHALL run only on the owner's machine or in free notebook sessions, with no Azure resource and no paid service. Production SHALL NOT depend on the pipeline's code or its dependencies; it SHALL only receive the exported model files.

#### Scenario: Backend independent of training
- **GIVEN** the training pipeline and its dependencies exist in the repository
- **WHEN** the backend container image is built
- **THEN** the image contains none of the pipeline's code or training dependencies

#### Scenario: No cloud cost
- **WHEN** a full training run completes
- **THEN** it used no Azure resource and no paid service

### Requirement: Training rules match the server's rules
The pipeline's game engine SHALL produce, for every shared rule test case, the same result as the server's rules: the cells each player owns, which cells are disabled, the candidate Us in the server's order, the scores, whose turn it is and whether the game is over. The same test case files SHALL run against both.

#### Scenario: A mark completes one U
- **GIVEN** a shared test case where a mark completes exactly one U
- **WHEN** the case runs against the training engine and against the server's rules
- **THEN** both report the same scored U, the same disabled cells, the same score and the same next player

#### Scenario: A mark completes several Us
- **GIVEN** a shared test case where a mark completes two Us
- **WHEN** the case runs against both
- **THEN** both report the same candidate Us in the same order

#### Scenario: The notch is not checked
- **GIVEN** a shared test case where a U's notch cell belongs to the opponent
- **WHEN** the case runs against both
- **THEN** both count the U as complete

#### Scenario: Engines disagree
- **GIVEN** the training engine gives a different result from the server's rules on a shared case
- **WHEN** the training test suite runs
- **THEN** the suite fails

### Requirement: Self-play without hand-written strategy
The pipeline SHALL train models only from games the networks play against themselves, starting from random weights. No hand-written move choice, evaluation formula, imitation of a rule-based bot or opening book SHALL be used to train or select a move.

#### Scenario: Training starts from scratch
- **WHEN** a new training run starts
- **THEN** its first network has random weights and its first games are played by that network

### Requirement: One model for every board size
A model SHALL accept any board from 8x8 to 30x30 with width greater than or equal to height, and SHALL be trained on boards across that whole range before it can be chosen as a difficulty level.

#### Scenario: Level candidates have seen every size
- **GIVEN** a checkpoint saved before training reached 30x30 boards
- **WHEN** difficulty levels are chosen
- **THEN** that checkpoint is not a candidate

### Requirement: 1 vs 1 training with room for more players
The pipeline SHALL train models on 1 vs 1 games. The models' input and outputs SHALL nevertheless support up to 5 seats, as `ai-model-format` defines, so later training for more players can continue from them.

#### Scenario: Shapes ready for 5 players
- **WHEN** a model is exported
- **THEN** its input has planes for 5 seats and its value output has one entry per seat plus a draw entry

### Requirement: Runs resume after an interruption
A training run SHALL periodically save everything needed to continue: the network, the optimizer state, the stored self-play games, the random states and the curriculum stage. A run started from those saved files SHALL continue where the previous one stopped. Saved checkpoints SHALL be kept, not overwritten.

#### Scenario: Notebook session ends
- **GIVEN** a run saved its state at iteration 120 and its session then ended
- **WHEN** a new run starts from that saved state
- **THEN** it continues from iteration 121 with the same network, stored games and curriculum stage

#### Scenario: Checkpoints kept
- **GIVEN** a run has saved checkpoints at iterations 100 and 120
- **WHEN** the run saves at iteration 140
- **THEN** the checkpoints from iterations 100 and 120 still exist

### Requirement: Promotion gate
A new checkpoint SHALL become the current best only if it wins more than 55% of an evaluation match against the current best, with sides and board sizes balanced. Self-play SHALL always use the current best network.

#### Scenario: Candidate wins
- **WHEN** a candidate wins 58% of its evaluation match against the current best
- **THEN** it becomes the current best and self-play uses it from then on

#### Scenario: Candidate does not win enough
- **WHEN** a candidate wins 52% of its evaluation match
- **THEN** the current best does not change

### Requirement: Elo ladder per board size
The pipeline SHALL rate the uniform random player and every level candidate with an Elo rating, separately for small (8 to 12), medium (13 to 20) and large (21 to 30) boards, with the random player fixed at 0. Each player SHALL be rated with the move-sampling settings it would use in production. The pipeline SHALL produce a report of the ratings.

#### Scenario: Ratings per bucket
- **WHEN** the ladder runs over the random player and three candidates
- **THEN** the report gives each of them a rating for small, medium and large boards, with the random player at 0 in each

#### Scenario: Rated as it will play
- **GIVEN** a candidate tried as Medium with an opening temperature and a near-best band
- **WHEN** it plays its ladder games
- **THEN** it picks its moves with those same settings

### Requirement: Three difficulty levels with measured gaps
The pipeline SHALL give each of Easy, Medium and Hard a target Elo per board-size bucket, about 200 Elo apart and rising from Easy to Hard. A level's Elo range SHALL be its target plus or minus a margin smaller than half the gap, so ranges never overlap. It SHALL output a level table that lists each level's AIs.

#### Scenario: Levels are ordered in every bucket
- **WHEN** the level table is produced
- **THEN** in each of the small, medium and large buckets, every Hard AI is rated above every Medium AI, and every Medium AI above every Easy AI

#### Scenario: Ranges do not overlap
- **GIVEN** targets 200 Elo apart in a bucket
- **WHEN** the level ranges are set
- **THEN** each range is narrower than 200 Elo and no two ranges overlap

### Requirement: Several AIs per difficulty level
Each level SHALL have one or more AIs, up to a configured maximum per level. Every AI of a level SHALL be a distinct model, with its own sampling settings per bucket, and SHALL be rated inside the level's Elo range in every bucket. A model SHALL NOT belong to two levels.

#### Scenario: Level table contents
- **WHEN** the level table is produced
- **THEN** each of `easy`, `medium` and `hard` lists one or more AIs, and each AI names a model file and, for each bucket, its opening temperature, opening length, near-best band and temperature

#### Scenario: Candidate outside the range
- **GIVEN** a checkpoint rated inside Medium's range on small and medium boards but below it on large boards, even after tuning its settings
- **WHEN** the level table is produced
- **THEN** that checkpoint is not one of Medium's AIs

#### Scenario: Maximum per level
- **GIVEN** a maximum of 3 AIs per level and 5 checkpoints that fit Medium's range
- **WHEN** the level table is produced
- **THEN** Medium lists 3 AIs

#### Scenario: Several training runs
- **GIVEN** models from two training runs with different random seeds
- **WHEN** the level table is produced
- **THEN** a level may list AIs from both runs, as long as each is inside the level's range

### Requirement: Exported models match the trained models
Every exported model SHALL give, on a set of check positions, the same policy and value outputs as the trained network it came from, within a small numeric tolerance. An export that does not SHALL be rejected.

#### Scenario: Export check passes
- **WHEN** a checkpoint is exported and its outputs on the check positions match the trained network within tolerance
- **THEN** the export is accepted with its manifest

#### Scenario: Export check fails
- **WHEN** an exported model's outputs differ from the trained network beyond the tolerance
- **THEN** the export is rejected and no model file is produced
