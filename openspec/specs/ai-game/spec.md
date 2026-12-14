# ai-game Specification

## Purpose

Lets a single user start and play a 1 vs 1 game against the AI at a chosen difficulty, at once, without a game name, a waiting room or other players, under the same game rules as any other game.

## Requirements

### Requirement: Create a game against the AI
The system SHALL let a user start a game against the AI by sending `create_ai_game` with `username`, `color`, `difficulty`, `boardWidth`, `boardHeight` and, optionally, `timer`, over the tab's shared connection to `/api/ws`. When the input is valid, the system SHALL create a 2-player game with the user and an AI player and start it at once.

#### Scenario: Valid request
- **WHEN** a connected user sends `create_ai_game` with username "Esteban", color "red", difficulty `medium`, board 10 x 8 and timer `normal`
- **THEN** the system creates a game with "Esteban" and an AI player, board 10 x 8 and timer `normal`, and starts it

#### Scenario: Timer omitted
- **WHEN** a user sends a valid `create_ai_game` without `timer`
- **THEN** the game has timer `none`

### Requirement: Fields of a game against the AI
The system SHALL apply the `create_game` rules for `username`, `color`, `boardWidth`, `boardHeight` and `timer` to `create_ai_game`, with the same error codes. It SHALL accept `difficulty` values `easy`, `medium`, `hard` and `very_hard` only, and SHALL reject anything else, including a missing value, with error code `invalid_difficulty` and field `difficulty`.

#### Scenario: Invalid difficulty
- **WHEN** a user sends `create_ai_game` with difficulty `expert`
- **THEN** the system replies `error` with code `invalid_difficulty` and field `difficulty`, and creates no game

#### Scenario: Invalid board
- **WHEN** a user sends `create_ai_game` with board 8 x 10 (width smaller than height)
- **THEN** the system replies `error` with code `invalid_board`, and creates no game

### Requirement: Errors of a game against the AI
When a `create_ai_game` breaks several rules, the system SHALL report only the first one, in this order: `already_in_game`, `ai_unavailable`, `invalid_username`, `invalid_color`, `invalid_difficulty`, `invalid_board`, `invalid_timer`, then `username_taken`. A rejected request SHALL change nothing.

#### Scenario: Already in a game
- **GIVEN** the user's connection already hosts or plays a game
- **WHEN** it sends `create_ai_game`
- **THEN** the system replies `error` with code `already_in_game`

#### Scenario: Several errors
- **WHEN** a user sends `create_ai_game` with an invalid color and an invalid difficulty
- **THEN** the system replies only `invalid_color`

### Requirement: Mode unavailable
While no AI model is loaded, the system SHALL reject `create_ai_game` with error code `ai_unavailable` and create no game.

#### Scenario: No models deployed
- **GIVEN** the backend runs without any AI model loaded
- **WHEN** a user sends a valid `create_ai_game`
- **THEN** the system replies `error` with code `ai_unavailable`

### Requirement: The AI player
The AI player SHALL be named after its difficulty: "AI (Easy)", "AI (Medium)", "AI (Hard)" or "AI (Very Hard)". Its color SHALL be chosen at random among the colors other than the user's. It SHALL have no connection, and it SHALL play as `ai-opponent` describes.

#### Scenario: Name and color
- **WHEN** a user with color "red" starts a game at difficulty `hard`
- **THEN** the other player is named "AI (Hard)" and its color is not "red"

### Requirement: User name cannot match the AI's name
The system SHALL reject a `create_ai_game` whose username matches the AI player's name for the chosen difficulty, ignoring case and surrounding whitespace, with error code `username_taken` and field `username`.

#### Scenario: User calls themselves like the AI
- **WHEN** a user sends `create_ai_game` with username " ai (easy) " and difficulty `easy`
- **THEN** the system replies `error` with code `username_taken` and field `username`

### Requirement: Game against the AI starts at once
On a valid `create_ai_game`, the system SHALL shuffle the two players into a random turn order, create an empty board and send `game_started` with the full game state to the user. The game SHALL then go through the usual preparation phase. There SHALL be no `game_created`, no waiting room and no wait alert.

#### Scenario: Started right away
- **WHEN** a user sends a valid `create_ai_game`
- **THEN** the user's next message is `game_started`, whose state shows a preparation phase and both players in the turn order

#### Scenario: Either player may start
- **WHEN** many games against the AI are started
- **THEN** in some the user has the first turn and in others the AI does

### Requirement: Games against the AI are listed but cannot be joined
A game against the AI SHALL have an internal identifier, used as its `name` in game summaries, that no user-chosen game name can match. It SHALL be listed in `games_list` as `game-lobby` describes. It SHALL NOT take a game name from other users, and a `join_game` naming it SHALL be rejected with `game_in_progress`.

#### Scenario: Listed in the lobby
- **GIVEN** client A is subscribed to the lobby
- **WHEN** a user starts a game against the AI, and later that game ends
- **THEN** client A receives a `games_list` with the game when it starts and a `games_list` without it when it ends

#### Scenario: Cannot be joined
- **GIVEN** a game against the AI is listed
- **WHEN** another user sends `join_game` with that game's `name`
- **THEN** the system replies `error` with code `game_in_progress`

#### Scenario: Game names stay free
- **GIVEN** a game against the AI is in progress
- **WHEN** another user creates a game with any valid name
- **THEN** the name is not rejected because of the game against the AI

### Requirement: Leaving a game against the AI
When the user leaves a game against the AI after its preparation, by `leave_game`, by closing the connection or by being expelled for inactivity, the system SHALL end the game with the AI player as the winner and remove it. During preparation the game SHALL be abandoned as `game-preparation` describes. Either way, the user's connection SHALL be free to start or join another game.

#### Scenario: User leaves during play
- **GIVEN** a game against the AI is past its preparation
- **WHEN** the user sends `leave_game`
- **THEN** the user receives `game_left`, the game is removed, and the user can send `create_ai_game` again

#### Scenario: Connection closes
- **GIVEN** a game against the AI is in progress
- **WHEN** the user's connection closes
- **THEN** the game is removed

### Requirement: Play vs AI form
The client SHALL offer a "Play vs AI" form with fields for name, the six colors, difficulty ("Easy", "Medium" preselected, "Hard", "Very Hard"), board width/height (8 x 8 preselected) and timer ("No timer" preselected, "Slow 60-15", "Normal 30-10", "Fast 10-5"), and "Start" and "Cancel" buttons. It SHALL block submission while client-side rules fail and show server errors on the matching field. All UI text SHALL be in English.

#### Scenario: Defaults
- **WHEN** the user opens the "Play vs AI" form
- **THEN** "Medium", 8 x 8 and "No timer" are selected

#### Scenario: Server error on a field
- **WHEN** the server replies `username_taken` to the form's request
- **THEN** the form shows the error on the name field and the user stays on the form

#### Scenario: Cancel
- **WHEN** the user clicks "Cancel"
- **THEN** the client returns to the lobby and sends nothing to the server

### Requirement: Form buttons locked while starting
From the moment a valid "Play vs AI" form sends `create_ai_game` until the server answers, the form SHALL disable its "Start" and "Cancel" buttons. An `error` reply SHALL end the lock and keep the user on the form.

#### Scenario: Waiting for the server
- **WHEN** the user clicks "Start" with valid fields
- **THEN** "Start" and "Cancel" are disabled until the server answers

### Requirement: From the form to the game screen
The `game_started` of a game against the AI SHALL carry, besides `state`, `game`: the game's summary as in `game_created`, since no `game_created` came first. When it arrives after the form sent `create_ai_game`, the client SHALL show the game screen directly, with the AI player shown by its name and color (from `game`) like any other player.

#### Scenario: Game screen opens
- **GIVEN** the user submitted the "Play vs AI" form
- **WHEN** `game_started` arrives
- **THEN** the user sees the game screen with themselves and "AI (Medium)" in the player list
