# ai-training Specification

## Purpose

Produces the neural network models that play against users, offline and at no cost: it trains them by self-play under the server's exact game rules, keeps and rates checkpoints, and picks the Easy, Medium, Hard and Very Hard models.

## Requirements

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
The pipeline SHALL train models only from self-play games, starting from random weights. Self-play games are played by the trained network against itself or against an opponent from a pool of the uniform random player and earlier checkpoints of the same run. Only the positions where the trained network moves SHALL become policy training targets. No hand-written move choice, evaluation formula, imitation of a rule-based bot or opening book SHALL be used to train or select a move.

#### Scenario: Training starts from scratch
- **WHEN** a new training run starts
- **THEN** its first network has random weights and its first games are played by that network

#### Scenario: Game against a pool opponent
- **GIVEN** a self-play game between the trained network and the random player
- **WHEN** its training examples are produced
- **THEN** only the positions where the trained network was to move are examples, and none of the random player's moves is a policy target

### Requirement: One model for every board size
A model SHALL accept any board from 8x8 to 30x30 with width greater than or equal to height. It SHALL be trained through every stage of the curriculum, whose final stage reaches a configured largest size (16x16 by default), before it can be chosen as a difficulty level. Boards larger than the final stage's SHALL be covered by the evaluation of the network alone, not by training.

#### Scenario: Level candidates finished the curriculum
- **GIVEN** a checkpoint saved before the final curriculum stage
- **WHEN** difficulty levels are chosen
- **THEN** that checkpoint is not a candidate

#### Scenario: Large boards are evaluated, not trained
- **GIVEN** a run whose final stage reaches 16x16
- **WHEN** the network alone is evaluated
- **THEN** it is evaluated on large boards (21 to 30) too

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

### Requirement: Self-play network
Self-play SHALL use the latest trained network by default. When the promotion gate is off, every trained network SHALL become the current best, and the evaluation of the network alone SHALL pick the checkpoint to export.

#### Scenario: Self-play follows the latest network
- **GIVEN** a run with default settings
- **WHEN** an iteration's self-play games are played
- **THEN** they are played by the network as trained so far, not by an earlier best

### Requirement: Promotion gate
A run MAY enable a promotion gate. With it, a new checkpoint SHALL become the current best only if it wins more than 55% of an evaluation match against the current best, with sides and board sizes balanced, and both sides SHALL play with the network alone, without search, using production's move-sampling settings.

#### Scenario: The gate plays as production
- **GIVEN** a run with the gate enabled
- **WHEN** the gate match is played
- **THEN** every move of both sides comes from the network's outputs and the sampling settings, with no search

#### Scenario: Candidate wins
- **GIVEN** a run with the gate enabled
- **WHEN** a candidate wins 58% of its evaluation match against the current best
- **THEN** it becomes the current best

#### Scenario: Candidate does not win enough
- **GIVEN** a run with the gate enabled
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

#### Scenario: Rated without search
- **WHEN** any player of the ladder other than the random player picks a move
- **THEN** the move comes from the network's outputs and the sampling settings, with no search

#### Scenario: Only neighbours play each other
- **GIVEN** a ladder configured with pair offsets 1 and 2, over checkpoints in training order
- **WHEN** the ladder runs
- **THEN** each checkpoint plays, with each setting, the same setting of the next one and the one after it, plays its own other settings, and the random player plays only the first checkpoint, and every player is still rated

#### Scenario: Ratings do not drift along a chain
- **GIVEN** 24 players 100 Elo apart in which each plays only its neighbours
- **WHEN** the ratings are computed
- **THEN** each is within 170 Elo of its true rating: the solver runs until the ratings settle and the virtual draw against the random player is small

### Requirement: Evaluation of the network alone
At a fixed interval of iterations, the pipeline SHALL evaluate the trained network alone, without search and with production's move-sampling settings, against fixed opponents: the uniform random player and frozen checkpoints. It SHALL play at least 100 games per board-size bucket (small, medium and large), including rectangular boards, and record the results per bucket with the run's progress. The opponents SHALL stay the same for the whole run.

#### Scenario: Results per bucket
- **WHEN** the evaluation runs
- **THEN** the run's progress records, for each of small, medium and large boards and each opponent, the network's share of points over at least 100 games

#### Scenario: Same opponents for the whole run
- **GIVEN** a run evaluated at iterations 100 and 200
- **WHEN** the two evaluations are compared
- **THEN** both played the same opponents on the same board sizes

### Requirement: Four difficulty levels with measured gaps
The pipeline SHALL give each of Easy, Medium, Hard and Very Hard a target Elo per board-size bucket, a configured gap apart (about 200 Elo, or a fraction of each bucket's best rating) and rising from Easy to Very Hard. A level's Elo range SHALL be its target plus or minus a margin smaller than half the gap, so ranges never overlap. It SHALL output a level table that lists each level's AIs.

#### Scenario: Levels are ordered in every bucket
- **WHEN** the level table is produced
- **THEN** in each of the small, medium and large buckets, every Very Hard AI is rated above every Hard AI, every Hard AI above every Medium AI, and every Medium AI above every Easy AI

#### Scenario: Spacing relative to each bucket's best rating
- **GIVEN** buckets whose Elo scales stretch differently (large boards four times as fast as small ones) and a gap of 10% of the best rating
- **WHEN** the level table is produced
- **THEN** a checkpoint 10% below the best on every bucket fills each level, where a fixed 200 Elo gap would leave Hard and Easy empty

#### Scenario: Every level plays with noise
- **WHEN** the level table is produced
- **THEN** every AI of every level, Very Hard included, has sampling settings with noise (a band below 1 or a temperature above 0 after the opening), so no AI always plays its top-ranked move

#### Scenario: Noise stays among the best moves
- **WHEN** the level table is produced
- **THEN** every setting of every AI has a band of at least 0.4 (a move is played only if its probability is at least 40% of the best move's), and the table is refused if no sampling setting of the ladder meets it

#### Scenario: Ranges do not overlap
- **GIVEN** targets 200 Elo apart in a bucket
- **WHEN** the level ranges are set
- **THEN** each range is narrower than 200 Elo and no two ranges overlap

### Requirement: Several AIs per difficulty level
Each level SHALL have one or more AIs, up to a configured maximum per level. Every AI of a level SHALL be a distinct model, with its own sampling settings per bucket, and SHALL be rated inside the level's Elo range in every bucket. A model SHALL NOT belong to two levels.

#### Scenario: Level table contents
- **WHEN** the level table is produced
- **THEN** each of `easy`, `medium`, `hard` and `very_hard` lists one or more AIs, and each AI names a model file and, for each bucket, its opening temperature, opening length, near-best band and temperature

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
