# Spec Delta

## MODIFIED Requirements

### Requirement: Screens covered by the inactivity period
The client SHALL track inactivity only on the lobby list, the create-game form, the join form, the winner screen and the how-to-play guide. It SHALL NOT track inactivity in the waiting room or on the game screen; a host's inactivity in the waiting room is handled by the server, as `waiting-timeout` describes, and inactivity during a started game is handled by the server, as `inactivity-expulsion` describes. Entering a covered screen SHALL start a full inactivity period, and leaving it for an exempt screen SHALL stop the period and close any open alert.

#### Scenario: Idle on the lobby
- **GIVEN** the user is on the lobby with a live connection
- **WHEN** 1 minute passes without user input
- **THEN** the inactivity alert appears

#### Scenario: Idle in the how-to-play guide
- **GIVEN** the user is in the how-to-play guide with a live connection
- **WHEN** 1 minute passes without user input, while a scene's countdowns keep running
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

### Requirement: Disconnect when the user does not react
When the alert's 20 seconds run out, the client SHALL close its connection on purpose and SHALL return the user to the lobby in its disconnected state for inactivity, except in the how-to-play guide, where the user SHALL stay on the same page of the guide and find the lobby in that state when they return to it. The client SHALL NOT reconnect automatically.

#### Scenario: No reaction
- **GIVEN** the inactivity alert is open on the create-game form
- **WHEN** 20 seconds pass without the user activating "Stay connected"
- **THEN** the connection is closed, the alert closes and the user sees the lobby disconnected for inactivity

#### Scenario: No reaction in the guide
- **GIVEN** the inactivity alert is open in the scene "Clocks" of the how-to-play guide
- **WHEN** 20 seconds pass without the user activating "Stay connected"
- **THEN** the connection is closed, the alert closes and the user stays in the scene "Clocks"; going back to the lobby shows it disconnected for inactivity

#### Scenario: Reconnecting after an idle disconnect
- **GIVEN** the user was disconnected for inactivity
- **WHEN** the user clicks "Retry" and the new connection receives `games_list`
- **THEN** the list is shown and a new inactivity period starts
