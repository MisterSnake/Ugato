# Spec Delta

## MODIFIED Requirements

### Requirement: Game summary in the list
Each game in `games_list` SHALL be described with the same summary fields as `game_created`: `name`, `maxPlayers`, `boardWidth`, `boardHeight`, `timer`, `players` (each with `name`, `color` and `ai`, which is true for an AI player and false otherwise) and `status`, which is `waiting` before the game starts and `playing` after. For a game in progress, `players` SHALL list only the players still in it.

#### Scenario: Summary fields
- **GIVEN** "Esteban" created game "Partida 1" with color "red", maxPlayers 2, board 12 x 10 and timer `normal`
- **WHEN** a client receives `games_list`
- **THEN** the entry for "Partida 1" has maxPlayers 2, boardWidth 12, boardHeight 10, timer `normal`, players `[{name: "Esteban", color: "red", ai: false}]` and status `waiting`

#### Scenario: Status of a started game
- **GIVEN** "Duel" has started
- **WHEN** a client receives `games_list`
- **THEN** the entry for "Duel" has status `playing`

#### Scenario: AI player in the summary
- **GIVEN** "Esteban" (red) is playing against "AI (Hard)" (blue)
- **WHEN** a client receives `games_list`
- **THEN** that game's entry has players `[{name: "Esteban", color: "red", ai: false}, {name: "AI (Hard)", color: "blue", ai: true}]` and status `playing`

### Requirement: Waiting games listed first
The system SHALL list games in `games_list` in three groups: waiting games first, then games in progress, then games against the AI, whatever their status. Within each group, games SHALL be ordered from most recently created to oldest.

#### Scenario: Order by creation
- **GIVEN** "Partida 1" was created before "Duel" and neither has started
- **WHEN** a client receives `games_list`
- **THEN** "Duel" comes before "Partida 1"

#### Scenario: Games in progress last
- **GIVEN** "Partida 1" was created before "Duel", and "Duel" has started
- **WHEN** a client receives `games_list`
- **THEN** "Partida 1" comes before "Duel"

#### Scenario: Games in progress newest first
- **GIVEN** "Partida 1" was created before "Duel", and both have started
- **WHEN** a client receives `games_list`
- **THEN** "Duel" comes before "Partida 1"

#### Scenario: Games against the AI at the bottom
- **GIVEN** a game against the AI was created before "Partida 1" (waiting) and "Duel" (in progress)
- **WHEN** a client receives `games_list`
- **THEN** the order is "Partida 1", "Duel", then the game against the AI

#### Scenario: Games against the AI newest first
- **GIVEN** Esteban started a game against the AI before Ana started hers
- **WHEN** a client receives `games_list`
- **THEN** Ana's game comes before Esteban's, and both come after every other game

## ADDED Requirements

### Requirement: What counts as a game against the AI
A game SHALL count as a game against the AI when its players still in the game are exactly one user and one or more AI players. This rule SHALL decide both the order of `games_list` and how the lobby shows the game.

#### Scenario: One user and one AI
- **GIVEN** Esteban is playing against "AI (Medium)"
- **WHEN** the lobby lists the game
- **THEN** it counts as a game against the AI

#### Scenario: One user and several AIs
- **GIVEN** a game whose players still in it are Esteban and two AI players
- **WHEN** the lobby lists the game
- **THEN** it counts as a game against the AI

#### Scenario: Several users
- **GIVEN** a game whose players still in it are Esteban, Ana and one AI player
- **WHEN** the lobby lists the game
- **THEN** it does not count as a game against the AI

### Requirement: Rows of games against the AI
As an exception to the row described in "Lobby rows show the game status", the row of a game against the AI SHALL show "vs AI" in place of the game name, the user's name and color, the name and color of each AI player, the board as "W x H", the timer mode and "In progress". It SHALL NOT have a "Join" button and SHALL NOT show the game's internal identifier.

#### Scenario: Row against one AI
- **WHEN** the client receives `games_list` with a game where "Esteban" (red) plays "AI (Hard)" (blue) on 10 x 8 with timer `normal`
- **THEN** the row shows "vs AI", "Esteban", "AI (Hard)", "10 x 8", "Normal 30-10" and "In progress", and has no "Join" button

#### Scenario: Row against several AIs
- **WHEN** the client receives `games_list` with a game where "Esteban" plays two AI players
- **THEN** the row shows "vs AI", "Esteban" and both AI players' names

### Requirement: AI availability in the games list
Every `games_list` SHALL carry `aiAvailable`: true while the server can start games against the AI, as `ai-opponent` describes, and false otherwise.

#### Scenario: Models loaded
- **GIVEN** the server loaded its AI models
- **WHEN** a client sends `subscribe_lobby`
- **THEN** the reply `games_list` has `aiAvailable` true

#### Scenario: No models
- **GIVEN** the server runs without any AI model loaded
- **WHEN** a client sends `subscribe_lobby`
- **THEN** the reply `games_list` has `aiAvailable` false

### Requirement: Play vs AI button
When the latest `games_list` has `aiAvailable` true, the lobby SHALL show a "Play vs AI" button next to "Create game" that opens the "Play vs AI" form without sending anything to the server. The button SHALL be hidden when `aiAvailable` is false, and disabled whenever "Create game" is disabled.

#### Scenario: Mode available
- **WHEN** the client receives `games_list` with `aiAvailable` true
- **THEN** the lobby shows an enabled "Play vs AI" button next to "Create game"

#### Scenario: Mode unavailable
- **WHEN** the client receives `games_list` with `aiAvailable` false
- **THEN** the lobby shows no "Play vs AI" button

#### Scenario: Lobby disconnected
- **GIVEN** the lobby showed "Play vs AI"
- **WHEN** the connection closes
- **THEN** "Play vs AI" is disabled, like "Create game"

#### Scenario: Opens the form
- **WHEN** the user clicks "Play vs AI"
- **THEN** the "Play vs AI" form opens and no message is sent to the server
