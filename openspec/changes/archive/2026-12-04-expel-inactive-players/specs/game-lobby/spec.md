# Spec Delta

## ADDED Requirements

### Requirement: Disconnected lobby after an expulsion
When the server closed the connection after expelling the user from a game for inactivity, the disconnected lobby SHALL show "You were removed from the game for inactivity." instead of "Can't reach the server.", with the same "Retry" button and disabled "Create game". The client SHALL NOT reconnect automatically.

#### Scenario: Removed from a game for inactivity
- **GIVEN** the user is on the game screen
- **WHEN** `removed_for_inactivity` arrives and the server closes the connection
- **THEN** the user sees "You were removed from the game for inactivity.", a "Retry" button and a disabled "Create game", and not "Can't reach the server."

#### Scenario: Retry after an expulsion
- **GIVEN** the lobby shows "You were removed from the game for inactivity."
- **WHEN** the user clicks "Retry" and the new connection receives `games_list`
- **THEN** the list is shown and "Create game" is enabled
