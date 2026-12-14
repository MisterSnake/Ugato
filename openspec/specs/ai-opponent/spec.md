# ai-opponent Specification

## Purpose

Defines how the AI player behaves in a game: it plays by the normal rules with decisions from trained neural networks, at the strength of its difficulty level, with enough randomness that games differ, and it keeps the game going even when a model fails.

## Requirements

### Requirement: Decisions come from neural networks
Every move and choice of U of the AI player SHALL be decided from the outputs of a trained model that follows `ai-model-format`. The only exception SHALL be the last-resort random move when every model fails.

#### Scenario: Move from the model
- **GIVEN** a model whose policy strongly prefers cell (3, 4) among the empty cells
- **WHEN** it is the AI player's turn in the `mark` phase at a level with a narrow near-best band
- **THEN** the AI player marks cell (3, 4)

### Requirement: Plays by the game rules
The AI player SHALL only send actions the rules accept: it SHALL mark only empty cells, choose only one of the offered candidate Us, and act only on its own turn, with no vote open, outside preparation.

#### Scenario: Never marks a taken cell
- **GIVEN** a model whose highest policy score is on a cell that is not empty
- **WHEN** the AI player moves
- **THEN** it marks an empty cell

#### Scenario: Acts only on its own turn
- **GIVEN** it is the user's turn
- **WHEN** the user takes 20 seconds to move
- **THEN** the AI player sends no mark or choice during that time

### Requirement: Ready during preparation
During preparation the AI player SHALL declare itself ready between 0.5 and 1.5 seconds after the game starts.

#### Scenario: AI is ready
- **WHEN** a game against the AI starts
- **THEN** the preparation state shows 1 player ready within 1.5 seconds, and the user's `youReady` is still false

### Requirement: Move timing
The AI player SHALL make each move, mark or choice of U, no sooner than 0.5 seconds and, unless its model is slower, within 1.5 seconds after its turn or choice begins. It SHALL always complete the move within 5 seconds.

#### Scenario: Not instant
- **WHEN** the AI player's turn begins
- **THEN** its mark arrives no sooner than 0.5 seconds later

#### Scenario: Slow model
- **GIVEN** a model that takes longer than the time limit
- **WHEN** the AI player's turn begins
- **THEN** the AI player still moves within 5 seconds, using a fallback

### Requirement: Other games keep running while the AI thinks
While the AI player computes a move, the server SHALL keep handling every other message and timer, in that game and in all other games, without waiting for the computation.

#### Scenario: Another game is not delayed
- **GIVEN** an AI player whose model takes 2 seconds per move
- **WHEN** a player in another game marks a cell while that AI player is computing
- **THEN** that player's game receives the new `game_state` without waiting for the AI's move

### Requirement: Choosing a U
In the `choose` phase the AI player SHALL compare the candidate Us by the value its model gives to the position that follows each of them, seen from its opponent's view, and SHALL choose a candidate among those the near-best band keeps.

#### Scenario: Clearly better candidate
- **GIVEN** two candidate Us, where the model gives the opponent a much lower chance of winning after the second one
- **WHEN** the AI player chooses
- **THEN** it sends `choose_u` with index 1

#### Scenario: Choice that ends the game
- **GIVEN** the mark filled the last empty cell and completed two Us
- **WHEN** the AI player chooses
- **THEN** it chooses using the final result of each candidate rather than the model's value

### Requirement: AI players stay out of end votes
An AI player SHALL never send `propose_end` or `vote_end`. With N players who are not AI players and M AI players in a game, end votes SHALL consider only the N players, as `game-play` describes.

#### Scenario: Does not vote
- **GIVEN** Esteban, Ana and an AI player are playing
- **WHEN** Esteban proposes ending the game
- **THEN** the AI player sends no `vote_end` while the vote is open

#### Scenario: Never proposes
- **WHEN** a game against the AI is played to the end
- **THEN** the AI player never sends `propose_end`

### Requirement: One of the level's AIs per game
When a game against the AI starts, the server SHALL pick one of the chosen level's loaded AIs at random, from the game's random source, and that AI SHALL play the whole game. The AI player's name SHALL be the level's name whichever AI is picked.

#### Scenario: Picked at random
- **GIVEN** the level table lists three Medium AIs
- **WHEN** many Medium games are started with different random sources
- **THEN** each of the three AIs plays some of them

#### Scenario: Same AI for the whole game
- **GIVEN** a Medium game where the second Medium AI was picked
- **WHEN** the game is played to the end
- **THEN** every move and choice of U comes from the second Medium AI, unless a fallback applies

#### Scenario: Name does not reveal which AI
- **WHEN** any Medium AI is picked
- **THEN** the AI player is named "AI (Medium)"

### Requirement: Difficulty levels
Each AI SHALL use its model and the sampling settings the level table gives that AI for the game's board-size bucket: small (8 to 12), medium (13 to 20) or large (21 to 30), by the larger board dimension.

#### Scenario: Settings follow the board size
- **GIVEN** a level table whose first `easy` AI has a different temperature for small and large boards
- **WHEN** that AI plays on a 10x10 board and again on a 25x20 board
- **THEN** it uses the small-board settings the first time and the large-board settings the second time

### Requirement: Games differ
The AI player SHALL pick its moves with randomness: a random board symmetry for each model evaluation, a sampling temperature for its first moves, and a random pick among the moves the near-best band keeps afterwards. Two games where the user makes the same moves SHALL very likely differ.

#### Scenario: Same human moves, different games
- **GIVEN** two games at the same level and board, where the user makes the same moves
- **WHEN** both games are played with different random sources
- **THEN** the AI player's moves differ in at least one turn

#### Scenario: Reproducible with the same random source
- **GIVEN** two games with the same level, board, user moves and random source seed
- **WHEN** both are played
- **THEN** the AI player makes the same moves in both

### Requirement: Clearly best moves are not left to chance
When one move's probability is so far above the others that the near-best band keeps only that move, the AI player SHALL play it, whatever the random source, after its opening moves.

#### Scenario: Forced move
- **GIVEN** a position after the opening where the model gives one cell 0.94 and every other cell less than 0.05, at a level whose band is 80% of the best
- **WHEN** the AI player moves with any random source
- **THEN** it marks that cell

### Requirement: Fallbacks keep the game going
If the picked AI's model fails to run during a game, the AI player SHALL use the backup model for that decision. If the backup also fails, it SHALL make a random legal move (a random empty cell, or a random candidate U) and log an error. Its turn SHALL never be lost because of a model failure.

#### Scenario: Picked model broken
- **GIVEN** the picked Hard AI's model fails to run
- **WHEN** the AI player moves
- **THEN** it moves using the backup model

#### Scenario: Every model broken
- **GIVEN** every model fails to run
- **WHEN** the AI player's turn begins
- **THEN** it marks a random empty cell and an error is logged

### Requirement: Models checked at startup
At startup the server SHALL load every model named in the level table and refuse any model whose manifest format version or plane list it does not support. A refused model SHALL be left out of its level; a level left with no AI SHALL use the backup model. The mode SHALL be available only while the backup model is loaded.

#### Scenario: One AI of a level refused
- **GIVEN** Medium lists three AIs and one of them has an unsupported format version
- **WHEN** the server starts
- **THEN** that AI is refused and Medium games pick between the other two

#### Scenario: Every AI of a level refused
- **GIVEN** every Medium AI's manifest has an unsupported format version
- **WHEN** the server starts
- **THEN** Medium games use the backup model, and the mode stays available

#### Scenario: No usable model
- **GIVEN** no model can be loaded
- **WHEN** the server starts
- **THEN** the mode is unavailable
