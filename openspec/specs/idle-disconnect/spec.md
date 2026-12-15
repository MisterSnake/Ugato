# idle-disconnect Specification

## Purpose

Releases WebSocket connections that nobody is using: the client warns a user who has been inactive outside of a game and disconnects them if they do not react, without ever removing anyone from a game.

## Requirements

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

### Requirement: User input resets the inactivity period
Any pointer press, key press, touch, scroll or wheel event on the page SHALL count as activity and restart the 1-minute inactivity period while no alert is open. Messages received from the server SHALL NOT count as activity, and pointer movement alone SHALL NOT count as activity.

#### Scenario: Input restarts the period
- **GIVEN** the user is on the lobby and 50 seconds have passed without input
- **WHEN** the user scrolls the game list
- **THEN** the alert appears only after a further minute without input

#### Scenario: Lobby updates are not activity
- **GIVEN** the user is on the lobby without giving any input
- **WHEN** `games_list` updates keep arriving from the server
- **THEN** the alert still appears 1 minute after the user's last input

### Requirement: Inactivity alert
When the inactivity period runs out, the client SHALL show a modal alert saying the user will be disconnected for inactivity, with a countdown of the 20 seconds left and a "Stay connected" button that receives focus.

#### Scenario: Alert content
- **WHEN** the inactivity alert appears
- **THEN** it says the user will be disconnected, shows a countdown starting at 20 seconds and shows a focused "Stay connected" button

### Requirement: Only the alert's button keeps the connection
Activating "Stay connected" SHALL close the alert, keep the connection open and start a new inactivity period. While the alert is open, any other input SHALL NOT close it or stop its countdown.

#### Scenario: User stays connected
- **GIVEN** the inactivity alert is open
- **WHEN** the user activates "Stay connected" before the countdown ends
- **THEN** the alert closes, the connection stays open and a new 1-minute period starts

#### Scenario: Other input does not dismiss the alert
- **GIVEN** the inactivity alert is open
- **WHEN** the user presses a key or clicks outside the "Stay connected" button
- **THEN** the alert stays open and its countdown continues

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

### Requirement: No alert without a live connection
The inactivity period and the alert SHALL only exist while the connection is live, from the first `games_list` it receives until it closes. While the client is connecting or disconnected, the alert SHALL NOT appear. When the connection is lost, the client SHALL cancel the inactivity period, close any open alert and show the normal connection-lost state, not the inactivity one.

#### Scenario: Already disconnected
- **GIVEN** the lobby shows "Can't reach the server."
- **WHEN** 1 minute or more passes without user input
- **THEN** no inactivity alert appears

#### Scenario: Connection lost during the inactivity period
- **GIVEN** the user is on the lobby and 30 seconds have passed without input
- **WHEN** the connection closes unexpectedly
- **THEN** the lobby shows "Can't reach the server." and no inactivity alert appears afterwards

#### Scenario: Connection lost while the alert is open
- **GIVEN** the inactivity alert is open
- **WHEN** the connection closes unexpectedly
- **THEN** the alert closes and the lobby shows "Can't reach the server.", not the inactivity message

#### Scenario: Still connecting
- **GIVEN** the lobby shows "Loading games..."
- **WHEN** 1 minute or more passes without user input
- **THEN** no inactivity alert appears
