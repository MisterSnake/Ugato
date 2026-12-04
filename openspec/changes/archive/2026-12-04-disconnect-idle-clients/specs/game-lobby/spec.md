# Spec Delta

## MODIFIED Requirements

### Requirement: Disconnected lobby with manual retry
When the connection is lost or cannot be opened, the lobby SHALL replace the list with "Can't reach the server." and a "Retry" button, and "Create game" SHALL be disabled. When the client closed the connection because the user was inactive, the lobby SHALL show "You were disconnected for inactivity." instead of "Can't reach the server.", with the same "Retry" button and disabled "Create game". Retry SHALL open a new connection and subscribe again. The client SHALL NOT reconnect automatically.

#### Scenario: Connection lost on the lobby
- **GIVEN** the lobby is showing games
- **WHEN** the connection closes
- **THEN** the user sees "Can't reach the server.", a "Retry" button and a disabled "Create game"

#### Scenario: Connection lost on the form
- **GIVEN** the user is on the create-game form
- **WHEN** the connection closes
- **THEN** the user returns to the lobby in its disconnected state

#### Scenario: Disconnected for inactivity
- **GIVEN** the user did not react to the inactivity alert
- **WHEN** the client closes the connection
- **THEN** the user sees "You were disconnected for inactivity.", a "Retry" button and a disabled "Create game", and not "Can't reach the server."

#### Scenario: Retry succeeds
- **GIVEN** the lobby is disconnected
- **WHEN** the user clicks "Retry" and the new connection receives `games_list`
- **THEN** the list is shown and "Create game" is enabled

#### Scenario: No automatic reconnect
- **GIVEN** the lobby is disconnected
- **WHEN** the user does nothing
- **THEN** the client opens no new connection
