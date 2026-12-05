# game-preparation Specification

## Purpose

Gives the players of a game that has just started a short preparation time on the board before play begins, which ends early once every player declares they are ready.

## Requirements

### Requirement: Every game starts with a preparation phase
Every game SHALL begin in a preparation phase the moment it starts, whether it filled up or its host started it early. The phase SHALL last 30 seconds, counted by the server from when `game_started` is sent, unless it ends earlier because every player is ready.

#### Scenario: Full game prepares
- **GIVEN** "Partida 1" has maxPlayers 2 and 1 player, "Esteban"
- **WHEN** "Ana" joins "Partida 1"
- **THEN** Esteban and Ana receive `game_started` with a preparation of 30 seconds, 0 of 2 players ready

#### Scenario: Early start prepares
- **GIVEN** "Partida 1" has maxPlayers 4, players Esteban (host) and Ana, and a wait alert has been sent to Esteban
- **WHEN** Esteban sends `start_game`
- **THEN** Esteban and Ana receive `game_started` with a preparation of 30 seconds, 0 of 2 players ready

### Requirement: Preparation in the game state
`game_started` and `game_state` SHALL carry `preparation`: while the phase lasts, an object with the whole seconds left rounded up (`secondsLeft`), how many players still in the game are ready (`ready`), how many players are still in the game (`total`) and whether the viewer is ready (`youReady`); once play has begun, `null`. It SHALL NOT say which other players are ready.

#### Scenario: Preparation after some time
- **GIVEN** Esteban, Ana and Luis started a game 12.4 seconds ago and only Ana is ready
- **WHEN** Ana and Luis receive `game_state`
- **THEN** both see `secondsLeft` 18, `ready` 1 and `total` 3; Ana's `youReady` is true and Luis's is false

#### Scenario: No preparation during play
- **GIVEN** the preparation of a game has ended
- **WHEN** a player marks a cell
- **THEN** the `game_state` sent has `preparation` null

### Requirement: Declaring ready
During preparation, every player still in the game SHALL be able to declare themselves ready once by sending `player_ready`. It SHALL NOT be undone. Each accepted one SHALL send `game_state` to every player still in the game. A `player_ready` from a player already ready, outside preparation, or from a connection not in a started game SHALL get no reply and change nothing.

#### Scenario: A player gets ready
- **GIVEN** Esteban, Ana and Luis are in preparation and nobody is ready
- **WHEN** Ana sends `player_ready`
- **THEN** every player receives `game_state` with `ready` 1 of 3, and the preparation goes on

#### Scenario: Ready twice
- **GIVEN** Ana is ready and the preparation goes on
- **WHEN** Ana sends `player_ready` again
- **THEN** nobody receives anything and `ready` stays the same

#### Scenario: Ready during play
- **GIVEN** the preparation of a game has ended
- **WHEN** Ana sends `player_ready`
- **THEN** nobody receives anything

### Requirement: Play begins when everyone is ready
When every player still in the game is ready, the preparation SHALL end at once and play SHALL begin, whatever time is left. Every player SHALL receive one `game_state` with `preparation` null, showing the first player's turn.

#### Scenario: Last player gets ready
- **GIVEN** Esteban and Ana are in preparation with 20 seconds left, and Esteban is ready
- **WHEN** Ana sends `player_ready`
- **THEN** Esteban and Ana receive `game_state` with `preparation` null, and the first player in the turn order can mark a cell

### Requirement: Play begins when the countdown ends
When the preparation time runs out, the preparation SHALL end and play SHALL begin, however many players are ready. Every player still in the game SHALL receive `game_state` with `preparation` null.

#### Scenario: Nobody gets ready
- **GIVEN** Esteban and Ana started a game and neither sends `player_ready`
- **WHEN** 30 seconds pass
- **THEN** Esteban and Ana receive `game_state` with `preparation` null, and the first player in the turn order can mark a cell

### Requirement: Actions blocked during preparation
During preparation, the system SHALL reject `mark_cell`, `choose_u`, `propose_end` and `leave_game` from a player in the game without changing it, replying `error` with code `game_preparing`. The rejected player SHALL stay in the game.

#### Scenario: Mark during preparation
- **GIVEN** Ana is first in the turn order and the game is in preparation
- **WHEN** Ana sends `mark_cell` with an empty cell
- **THEN** Ana receives `error` with code `game_preparing` and the cell stays empty

#### Scenario: Leave during preparation
- **GIVEN** Esteban and Ana are in preparation
- **WHEN** Ana sends `leave_game`
- **THEN** Ana receives `error` with code `game_preparing`, not `game_left`, and she is still in the game

#### Scenario: Proposal during preparation
- **GIVEN** Ana is first in the turn order and the game is in preparation
- **WHEN** Ana sends `propose_end`
- **THEN** Ana receives `error` with code `game_preparing` and no vote is open

### Requirement: Disconnect during preparation
When the connection of a player closes during preparation, the player SHALL leave the game as in the rest of the game, and the countdown SHALL go on without restarting. If two or more players are still in the game, they SHALL receive `game_state` with the new `ready` and `total`; if every one of them is ready, play SHALL begin as when everyone gets ready.

#### Scenario: One of three disconnects
- **GIVEN** Esteban, Ana and Luis are in preparation with 18 seconds left, and only Ana is ready
- **WHEN** Luis's connection closes
- **THEN** Esteban and Ana receive `game_state` listing Luis as left, with `ready` 1 of 2 and `secondsLeft` 18

#### Scenario: The only player not ready disconnects
- **GIVEN** Esteban, Ana and Luis are in preparation, and Esteban and Ana are ready
- **WHEN** Luis's connection closes
- **THEN** Esteban and Ana receive `game_state` with `preparation` null, listing Luis as left

### Requirement: Game abandoned during preparation
When a player's connection closes during preparation and exactly one player is left, the game SHALL end with no winner. That player SHALL receive `game_over` with reason `abandoned`, empty `winners`, every score at 0 and the empty board, and the game SHALL be removed as at any other end.

#### Scenario: The other player disconnects
- **GIVEN** Esteban and Ana are in preparation
- **WHEN** Ana's connection closes
- **THEN** Esteban receives `game_over` with reason `abandoned` and winners `[]`, and the name of the game is free

### Requirement: Preparation overlay
While the game state has a preparation, the game screen SHALL show the board with an overlay saying the game starts in the seconds left, counting down every second, and naming the first player, as "You play first" for that player. It SHALL show "X/N ready" with the `ready` and `total` of the last state. The overlay SHALL disappear when a state with `preparation` null arrives.

#### Scenario: Overlay after the start
- **GIVEN** the user is Esteban and Ana is first in the turn order
- **WHEN** `game_started` arrives with a preparation of 30 seconds, 0 of 2 ready
- **THEN** the user sees the board, and over it "The game starts in 30", "Ana plays first" and "0/2 ready"

#### Scenario: Countdown goes down
- **GIVEN** the overlay shows "The game starts in 30"
- **WHEN** 3 seconds pass with no message
- **THEN** it shows "The game starts in 27"

#### Scenario: Overlay closes when play begins
- **GIVEN** the overlay is shown
- **WHEN** a `game_state` arrives with `preparation` null
- **THEN** the overlay is gone and the turn bar shows the first player's turn

### Requirement: No marking during preparation
While the game state has a preparation, the client SHALL NOT select or mark cells, and SHALL NOT show the "Mark" button, even for the first player in the turn order. The turn bar SHALL NOT say "Your turn!" until play begins.

#### Scenario: First player taps a cell during preparation
- **GIVEN** the user is first in the turn order and the game state has a preparation
- **WHEN** the user taps an empty cell
- **THEN** no cell is selected and the client sends nothing

### Requirement: Ready button
The overlay SHALL have an "I am ready" button that sends `player_ready`. Once pressed, or when the last state has `youReady` true, it SHALL be replaced by the text "Waiting for the others..." and SHALL NOT be shown again during that preparation.

#### Scenario: Pressing ready
- **GIVEN** the overlay is shown and the user is not ready
- **WHEN** the user presses "I am ready"
- **THEN** the client sends `player_ready` once and the overlay shows "Waiting for the others..." instead of the button

#### Scenario: Count updates after another player
- **GIVEN** the overlay shows "0/3 ready"
- **WHEN** a `game_state` arrives with `ready` 1 and `total` 3
- **THEN** the overlay shows "1/3 ready"
