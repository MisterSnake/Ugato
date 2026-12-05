# waiting-timeout Specification

## Purpose

Keeps a game that has not started open only while its host is paying attention to it: the server periodically asks the host to start with the players present, keep waiting or cancel, and closes the game and the host's connection when nobody answers.

## Requirements

### Requirement: Wait counter of a waiting game
Every game that has not started SHALL have a wait counter of 5 minutes, kept by the server and never sent to anyone. It SHALL start when the game is created and SHALL run while the game is waiting and no wait alert is open. Players joining or leaving SHALL NOT change it. It SHALL stop for good when the game starts or is removed.

#### Scenario: Counter starts with the game
- **GIVEN** a client created "Partida 1" with maxPlayers 3
- **WHEN** 5 minutes pass and the game still has room
- **THEN** the host receives a wait alert

#### Scenario: Joins do not reset the counter
- **GIVEN** "Partida 1" was created 4 minutes ago with maxPlayers 3
- **WHEN** "Ana" joins, and 1 more minute passes
- **THEN** the host receives a wait alert

#### Scenario: No alert after the start
- **GIVEN** "Duel" has maxPlayers 2 and was created 3 minutes ago
- **WHEN** "Ana" joins, the game starts, and 5 more minutes pass
- **THEN** no wait alert is sent

#### Scenario: No alert after a cancel
- **GIVEN** a client created "Partida 1" and cancelled it after 1 minute
- **WHEN** 5 more minutes pass
- **THEN** no wait alert is sent to that connection

### Requirement: Wait alert
When the wait counter reaches 0, the server SHALL send `wait_alert` with `seconds` (60) to the host alone. The alert SHALL stay open for 60 seconds unless the host answers it or the game starts or is removed. The joined players SHALL receive nothing.

#### Scenario: Only the host is alerted
- **GIVEN** "Partida 1" has the host and "Ana" and has room for a third player
- **WHEN** its wait counter reaches 0
- **THEN** the host receives `wait_alert` with seconds 60, and Ana receives no message

### Requirement: Keep waiting
While a wait alert is open, `keep_waiting` from the host SHALL close it, SHALL be answered with `wait_cleared` and SHALL restart the wait counter at 5 minutes. A `keep_waiting` received when the sender has no open wait alert SHALL get no reply.

#### Scenario: Host keeps waiting
- **GIVEN** the host of "Partida 1" has an open wait alert
- **WHEN** the host sends `keep_waiting`
- **THEN** the host receives `wait_cleared`, and the next wait alert arrives 5 minutes later if the game still has room

#### Scenario: Keep waiting without an alert
- **GIVEN** the host of "Partida 1" has no open wait alert
- **WHEN** the host sends `keep_waiting`
- **THEN** the server sends no reply and the wait counter is unchanged

#### Scenario: Joined player sends keep waiting
- **GIVEN** "Ana" has joined "Partida 1"
- **WHEN** Ana sends `keep_waiting`
- **THEN** the server sends no reply

### Requirement: Answers within the grace window
An answer to a wait alert (`keep_waiting`, `start_game` or `cancel_game`) that arrives within 500 ms after the alert's 60 seconds end SHALL be handled as if the alert were still open.

#### Scenario: Late keep waiting is accepted
- **GIVEN** the host's wait alert ended 300 ms ago
- **WHEN** the host's `keep_waiting` arrives
- **THEN** the host receives `wait_cleared` and the game stays open

### Requirement: Unanswered wait alert closes the game and the connection
When a wait alert ends unanswered, the server SHALL remove the game as a cancel does: free its name, send `game_closed` to every joined player and update the lobby. It SHALL then send `wait_expired` to the host and close the host's connection with close code 4001.

#### Scenario: Nobody answers
- **GIVEN** the host of "Partida 1" has an open wait alert and "Ana" has joined
- **WHEN** 60 seconds and the grace window pass without an answer
- **THEN** Ana receives `game_closed`, lobby subscribers receive a `games_list` without "Partida 1", the host receives `wait_expired` and the server closes the host's connection with code 4001

#### Scenario: Name is free after the expiry
- **GIVEN** "Partida 1" was closed because its wait alert went unanswered
- **WHEN** another client sends `create_game` with game name "Partida 1"
- **THEN** the game is created

### Requirement: Cancel answers the wait alert
A `cancel_game` from the host while a wait alert is open SHALL close the alert and cancel the game as usual. The host's connection SHALL stay open.

#### Scenario: Host cancels from the alert
- **GIVEN** the host of "Partida 1" has an open wait alert
- **WHEN** the host sends `cancel_game`
- **THEN** the host receives `game_cancelled`, no `wait_expired` follows, and the connection stays open

### Requirement: Game that fills up closes the wait alert
If the last seat is filled while a wait alert is open, the game SHALL start as usual and the alert SHALL be closed without any message about it.

#### Scenario: Last seat taken during the alert
- **GIVEN** "Partida 1" has maxPlayers 3, 2 players, and the host has an open wait alert
- **WHEN** "Luis" joins
- **THEN** every player receives `game_started`, and the host never receives `wait_expired`

### Requirement: Start a game early
The host SHALL be able to start a waiting game with the players present by sending `start_game`, once at least one wait alert has been sent for that game, if it has 2 or more players. The game SHALL start as a full game does, with `maxPlayers` set to the number of players, and any open wait alert SHALL close.

#### Scenario: Start from the alert
- **GIVEN** "Partida 1" has maxPlayers 4, players Esteban (host) and Ana, and the host has an open wait alert
- **WHEN** the host sends `start_game`
- **THEN** Esteban and Ana receive `game_started`, lobby subscribers receive a `games_list` where "Partida 1" is `playing` with maxPlayers 2, and no `wait_expired` follows

#### Scenario: Start after keeping waiting
- **GIVEN** the host of "Partida 1" answered a wait alert with `keep_waiting`, and the game has 3 of 5 players
- **WHEN** the host sends `start_game` before the next alert
- **THEN** the game starts with maxPlayers 3

### Requirement: Early start errors
A `start_game` SHALL be rejected with `start_unavailable` when the sender does not host a waiting game or no wait alert has been sent for that game yet, and otherwise with `not_enough_players` when the game has fewer than 2 players, checked in that order. A rejected `start_game` SHALL leave the game and any open alert unchanged.

#### Scenario: Before the first alert
- **GIVEN** "Partida 1" has 2 of 3 players and no wait alert has been sent
- **WHEN** the host sends `start_game`
- **THEN** the server replies `error` with code `start_unavailable` and the game keeps waiting

#### Scenario: Host alone
- **GIVEN** the host of "Partida 1" is its only player and has an open wait alert
- **WHEN** the host sends `start_game`
- **THEN** the server replies `error` with code `not_enough_players`, and the alert stays open with its countdown unchanged

#### Scenario: Joined player tries to start
- **GIVEN** "Ana" has joined "Partida 1", for which a wait alert has been sent
- **WHEN** Ana sends `start_game`
- **THEN** the server replies `error` with code `start_unavailable`

#### Scenario: Start after the game started
- **GIVEN** "Partida 1" filled up and started
- **WHEN** its host sends `start_game`
- **THEN** the server replies `error` with code `start_unavailable` and the game goes on

### Requirement: Wait alert on the waiting screen
On `wait_alert`, the host's client SHALL show a modal alert saying the game is still waiting for players. It SHALL show a countdown of the 60 seconds, a focused "Keep waiting" button, a "Cancel game" button and, only while the game has 2 or more players, a "Start now" button. All UI text SHALL be in English.

#### Scenario: Alert with enough players
- **GIVEN** the host is on the waiting screen with 2 of 3 players
- **WHEN** `wait_alert` arrives
- **THEN** the alert shows a countdown starting at 60 seconds, a focused "Keep waiting" button, "Start now" and "Cancel game"

#### Scenario: Alert with the host alone
- **GIVEN** the host is on the waiting screen with 1 of 3 players
- **WHEN** `wait_alert` arrives
- **THEN** the alert shows "Keep waiting" and "Cancel game" and no "Start now"

#### Scenario: Start now follows the roster
- **GIVEN** the wait alert is open and the game has 1 player
- **WHEN** a `game_updated` arrives with "Ana" added
- **THEN** the alert shows "Start now"

### Requirement: Answering the wait alert on screen
"Keep waiting" SHALL send `keep_waiting` and close the alert. "Start now" SHALL send `start_game`. "Cancel game" SHALL cancel the game as the waiting screen's "Cancel game" does. After a click, the alert's buttons SHALL stay disabled until the server answers. Other input SHALL NOT close the alert.

#### Scenario: Keep waiting closes the alert
- **GIVEN** the wait alert is open
- **WHEN** the user clicks "Keep waiting"
- **THEN** the client sends `keep_waiting`, the alert closes and the waiting screen is shown

#### Scenario: Start now starts the game
- **GIVEN** the wait alert is open with 2 players
- **WHEN** the user clicks "Start now" and `game_started` arrives
- **THEN** the client sent `start_game` once and the user sees the game screen

#### Scenario: Cancel from the alert
- **GIVEN** the wait alert is open
- **WHEN** the user clicks "Cancel game"
- **THEN** the client sends `cancel_game` and the user is on the lobby with no notice

#### Scenario: Start rejected
- **GIVEN** the user clicked "Start now" and the last joined player left meanwhile
- **WHEN** the server replies `error` with code `not_enough_players`
- **THEN** the alert stays open with "Keep waiting" and "Cancel game" enabled and no "Start now"

#### Scenario: Other input does not dismiss the alert
- **GIVEN** the wait alert is open
- **WHEN** the user presses Escape or clicks outside the alert
- **THEN** the alert stays open and its countdown continues

### Requirement: Start now on the waiting screen
Once the host has received a wait alert for the game, the waiting screen SHALL show a "Start now" button next to "Cancel game". It SHALL be disabled, with the hint "At least 2 players are needed", while the game has fewer than 2 players. Clicking it SHALL send `start_game` and disable it until the server answers.

#### Scenario: Not shown before the first alert
- **GIVEN** the host is on the waiting screen with 2 of 3 players and has received no wait alert
- **WHEN** the waiting screen is shown
- **THEN** there is no "Start now" button

#### Scenario: Shown after keeping waiting
- **GIVEN** the host answered a wait alert with "Keep waiting" and the game has 2 of 3 players
- **WHEN** the user clicks "Start now"
- **THEN** the client sends `start_game` once and the button is disabled

#### Scenario: Disabled while the host is alone
- **GIVEN** the host answered a wait alert with "Keep waiting" and is the game's only player
- **WHEN** the waiting screen is shown
- **THEN** "Start now" is disabled and the hint "At least 2 players are needed" is shown

### Requirement: Alert ends with the game
The client SHALL close the wait alert when `game_started` arrives, when the connection closes, or when the user leaves the waiting screen. When its countdown reaches 0, the client SHALL keep the alert open with its buttons disabled until the server closes the game, and SHALL NOT send any message.

#### Scenario: Game fills during the alert
- **GIVEN** the wait alert is open
- **WHEN** `game_started` arrives
- **THEN** the alert closes and the user sees the game screen

#### Scenario: Countdown reaches 0
- **GIVEN** the wait alert is open
- **WHEN** its countdown reaches 0
- **THEN** the client sends nothing, and the alert stays until `wait_expired` arrives and the connection closes
