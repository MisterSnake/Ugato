# Spec Delta

## MODIFIED Requirements

### Requirement: Waiting screen locks the user in the game
After a game is created, the client SHALL show a waiting screen with the game name, the player list, the player count as "players / maxPlayers", the board size, the timer mode, and a "Cancel game" action, plus the "Start now" action once `waiting-timeout` allows it. No other menu SHALL be reachable while the game exists. When the connection is lost or the page is reloaded while a game is waiting, the client SHALL show the lobby with the notice "Connection lost, the game was removed" once, except when the server closed the connection after `wait_expired`. All UI text SHALL be in English.

#### Scenario: Waiting screen shown after creation
- **WHEN** the server replies `game_created` for "Partida 1" by "Esteban" (red) with maxPlayers 2, board 12 x 10 and timer `normal`
- **THEN** the user sees "Waiting for players...", "Partida 1", "Esteban (host)", "1 / 2", "12 x 10", "Normal 30-10" and a "Cancel game" button, and no other navigation

#### Scenario: Cancel returns to home
- **GIVEN** the user is on the waiting screen
- **WHEN** the user clicks "Cancel game"
- **THEN** the game is cancelled and the user returns to the lobby, which shows the current list of open games and an enabled "Create game" button, without opening a new connection

#### Scenario: Connection lost while waiting
- **GIVEN** the user is on the waiting screen
- **WHEN** the connection to the server is lost
- **THEN** the user returns to the lobby, sees the notice "Connection lost, the game was removed", and the lobby is in its disconnected state with a "Retry" button

#### Scenario: Page refreshed while waiting
- **GIVEN** the user is on the waiting screen
- **WHEN** the user refreshes the page
- **THEN** the lobby shows the notice "Connection lost, the game was removed"

#### Scenario: Notice is not repeated
- **GIVEN** the user has already seen the notice, or has cancelled the game
- **WHEN** the user refreshes the page
- **THEN** the lobby shows no notice

#### Scenario: No notice after an unanswered wait alert
- **GIVEN** the user is on the waiting screen and `wait_expired` arrived
- **WHEN** the server closes the connection
- **THEN** the lobby does not show "Connection lost, the game was removed", now or after a refresh
