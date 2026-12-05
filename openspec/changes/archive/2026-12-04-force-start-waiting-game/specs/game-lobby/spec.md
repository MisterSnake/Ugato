# Spec Delta

## ADDED Requirements

### Requirement: Disconnected lobby after an unanswered wait alert
When the server closed the connection after the user's game was closed because its wait alert went unanswered, the disconnected lobby SHALL show "Your game was closed because you did not answer." instead of "Can't reach the server.", with the same "Retry" button and disabled "Create game". The client SHALL NOT reconnect automatically.

#### Scenario: Wait alert left unanswered
- **GIVEN** the host's wait alert is open on the waiting screen
- **WHEN** `wait_expired` arrives and the server closes the connection
- **THEN** the user sees "Your game was closed because you did not answer.", a "Retry" button and a disabled "Create game", and not "Can't reach the server."

#### Scenario: Retry after an unanswered wait alert
- **GIVEN** the lobby shows "Your game was closed because you did not answer."
- **WHEN** the user clicks "Retry" and the new connection receives `games_list`
- **THEN** the list is shown and "Create game" is enabled
