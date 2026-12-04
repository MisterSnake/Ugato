# Spec Delta

## MODIFIED Requirements

### Requirement: Leaving a started game
A player, host included, SHALL leave a started game by sending `leave_game`, when their connection closes, or when the server expels them for inactivity as `inactivity-expulsion` describes. They SHALL be confirmed with `game_left` when they sent `leave_game`, and their connection SHALL then be free to create or join another game. Everyone still in the game SHALL receive `game_state` showing them as left.

#### Scenario: Player leaves mid-game
- **GIVEN** Esteban, Ana and Luis are playing
- **WHEN** Luis sends `leave_game`
- **THEN** Luis receives `game_left`, and Esteban and Ana receive `game_state` listing Luis as left

#### Scenario: Host disconnects mid-game
- **GIVEN** Esteban created the game and is playing with Ana and Luis
- **WHEN** Esteban's connection closes
- **THEN** the game continues for Ana and Luis, and neither receives `game_closed`

#### Scenario: Player expelled mid-game
- **GIVEN** Esteban, Ana and Luis are playing
- **WHEN** the server expels Luis for inactivity
- **THEN** Luis does not receive `game_left`, and Esteban and Ana receive `player_removed` and then `game_state` listing Luis as left

### Requirement: Connection lost during play
When the connection is lost or the page is reloaded during play, the client SHALL show the lobby, in its disconnected state when the connection was lost, with the notice "Connection lost, you left the game" once. When the server closed the connection after sending `removed_for_inactivity`, this requirement SHALL NOT apply.

#### Scenario: Connection lost while playing
- **GIVEN** the user is on the game screen
- **WHEN** the connection closes
- **THEN** the user sees "Connection lost, you left the game" and the lobby in its disconnected state

#### Scenario: Closed after an expulsion
- **GIVEN** the user is on the game screen
- **WHEN** `removed_for_inactivity` arrives and the connection closes
- **THEN** the user does not see "Connection lost, you left the game"
