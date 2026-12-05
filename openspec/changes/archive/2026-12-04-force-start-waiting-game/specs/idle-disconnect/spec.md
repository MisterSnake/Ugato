# Spec Delta

## MODIFIED Requirements

### Requirement: Screens covered by the inactivity period
The client SHALL track inactivity only on the lobby list, the create-game form, the join form and the winner screen. It SHALL NOT track inactivity in the waiting room or on the game screen; a host's inactivity in the waiting room is handled by the server, as `waiting-timeout` describes, and inactivity during a started game is handled by the server, as `inactivity-expulsion` describes. Entering a covered screen SHALL start a full inactivity period, and leaving it for an exempt screen SHALL stop the period and close any open alert.

#### Scenario: Idle on the lobby
- **GIVEN** the user is on the lobby with a live connection
- **WHEN** 1 minute passes without user input
- **THEN** the inactivity alert appears

#### Scenario: Idle in the waiting room
- **GIVEN** the user is in a waiting room
- **WHEN** 1 minute or more passes without user input
- **THEN** no inactivity alert appears and the connection stays open

#### Scenario: Idle during a game
- **GIVEN** the user is on the game screen and it is not their turn
- **WHEN** 1 minute or more passes without user input
- **THEN** the client's own inactivity alert does not appear and the client keeps the connection open

#### Scenario: A finished game starts a fresh period
- **GIVEN** the user is on the game screen
- **WHEN** the game ends and the winner screen appears
- **THEN** the alert appears only after 1 minute without input on the winner screen

#### Scenario: Moved into a game while the alert is open
- **GIVEN** the inactivity alert is open on a covered screen
- **WHEN** the user is moved to the waiting room or the game screen
- **THEN** the alert closes and no disconnect happens
