# inactivity-expulsion Specification

## Purpose

Removes absent or stalling players from a started game: the server counts how long each player leaves their own turn unplayed, warns them with an alert, and expels them and closes their connection when they do not react or keep stalling.

## Requirements

### Requirement: Inactivity counter
Every player of a started game SHALL have an inactivity counter, kept by the server, that starts at 60 seconds when the game starts and lasts until the game ends or the player leaves. It SHALL apply to games with every timer mode, `none` included.

#### Scenario: Counters start with the game
- **GIVEN** a game with timer `none`, players Ana and Esteban, Ana first in the turn order
- **WHEN** the game starts
- **THEN** both Ana's and Esteban's inactivity counters are at 60 seconds

### Requirement: Counter runs only on the player's own unplayed turn
A player's counter SHALL run only while it is their turn, in the `mark` or `choose` phase, with no vote open, no preparation (as `game-preparation` describes) and no inactivity alert open for them. At every other moment it SHALL keep its value.

#### Scenario: Counter runs on the player's turn
- **GIVEN** a game with timer `none` and it is Ana's turn with her counter at 60 seconds
- **WHEN** 45 seconds pass without a move
- **THEN** Ana's counter is at 15 seconds and Esteban's is still at 60 seconds

#### Scenario: Counter runs in the choose phase
- **GIVEN** a game with timer `none`, it is Ana's turn and her counter is at 50 seconds
- **WHEN** Ana's mark completes 2 Us and 10 seconds pass without a choice
- **THEN** Ana's counter is at 40 seconds

#### Scenario: Own vote freezes the counter
- **GIVEN** it is Esteban's turn and his counter is at 40 seconds
- **WHEN** Esteban proposes ending the game, the vote fails 20 seconds later, and then 5 seconds pass
- **THEN** Esteban's counter is at 35 seconds and it is still his turn

#### Scenario: Voting in another player's vote does not touch the counter
- **GIVEN** Esteban opened a vote on his turn and Ana's counter is at 30 seconds
- **WHEN** Ana votes to keep playing
- **THEN** Ana's counter is still at 30 seconds

#### Scenario: Counter still during preparation
- **GIVEN** a game with timer `none`, Ana first in the turn order, has just started
- **WHEN** the 30 seconds of preparation pass without Ana getting ready
- **THEN** Ana's counter is at 60 seconds when play begins, and she has received no inactivity alert

### Requirement: A move resets the counter
When a player's turn ends with a move of their own, a mark that completes no U or exactly one U, or a `choose_u` they sent, their counter SHALL be reset to 60 seconds. This SHALL hold even if an alert was shown to them during that turn.

#### Scenario: Mark resets the counter
- **GIVEN** it is Ana's turn and her counter is at 12 seconds
- **WHEN** Ana marks a cell and completes no U
- **THEN** Ana's counter is at 60 seconds and it is the next player's turn

#### Scenario: Move after an answered alert
- **GIVEN** Ana answered an inactivity alert on her turn and her counter then ran down to 40 seconds
- **WHEN** Ana marks a cell and completes no U
- **THEN** Ana's counter is at 60 seconds

### Requirement: A lost turn freezes the counter
When a player's turn ends without a move of their own, because their clock ran out or because the server chose a U for them when their choose clock ran out, their counter SHALL NOT be reset. It SHALL stay frozen at its value and resume from it on their next turn.

#### Scenario: Idle time adds up across lost turns
- **GIVEN** a game with timer `fast`, Ana and Esteban, it is Ana's turn with her clock at 10 seconds and her counter at 60 seconds
- **WHEN** Ana's clock runs out without a move, Esteban moves, and 4 seconds of Ana's next turn pass
- **THEN** Ana's counter is at 46 seconds

#### Scenario: Server choice does not reset the counter
- **GIVEN** a game with timer `normal`, Ana's counter is at 45 seconds when her mark completes 2 Us
- **WHEN** her choose clock runs out and the server chooses a U for her
- **THEN** Ana's counter stays at its value when the choose clock ran out, and resumes from it on her next turn

### Requirement: Inactivity alert
When a player's counter reaches 0, the system SHALL, unless an expulsion rule applies, send that player alone `inactivity_alert` with `seconds` 20 and count it as one alert received in this game. The alert SHALL last 20 seconds whatever happens to the turn meanwhile.

#### Scenario: Alert on an untimed turn
- **GIVEN** a game with timer `none`, it is Ana's turn, her counter is at 60 seconds and she has received no alert
- **WHEN** 60 seconds pass without a move
- **THEN** only Ana receives `inactivity_alert` with seconds 20

#### Scenario: Alert outlives the turn
- **GIVEN** a game with timer `slow`, it is Ana's turn with her clock and her counter both at 60 seconds
- **WHEN** 60 seconds pass without a move
- **THEN** Ana receives `inactivity_alert`, then loses the turn to the clock, and the alert keeps counting down on Esteban's turn

### Requirement: Answering the alert
A player with an open alert SHALL answer it by sending `still_here`. The system SHALL then close the alert, reset their counter to 60 seconds and send them `inactivity_cleared`. A `still_here` that arrives within 500 milliseconds after the alert's 20 seconds SHALL be accepted. A `still_here` sent with no alert open SHALL be ignored.

#### Scenario: Alert answered in time
- **GIVEN** Ana has an open alert with 8 seconds left
- **WHEN** Ana sends `still_here`
- **THEN** Ana receives `inactivity_cleared`, her counter is at 60 seconds and she stays in the game

#### Scenario: Answer off-turn keeps the counter frozen
- **GIVEN** Ana's alert opened on her turn, the turn passed to Esteban, and Ana's alert is still open
- **WHEN** Ana sends `still_here` during Esteban's turn
- **THEN** Ana's counter is at 60 seconds and stays there until her next turn

#### Scenario: Answer within the grace window
- **GIVEN** Ana's alert ran out 300 milliseconds ago
- **WHEN** Ana's `still_here` arrives
- **THEN** Ana receives `inactivity_cleared` and stays in the game

#### Scenario: Answer without an alert
- **GIVEN** Ana has no open alert
- **WHEN** Ana sends `still_here`
- **THEN** nothing changes and Ana receives no reply

### Requirement: Expulsion for an unanswered alert
When a player's alert ends, 20 seconds and the grace window after it was sent, without `still_here`, the system SHALL expel them, whether or not it is their turn.

#### Scenario: Alert ignored
- **GIVEN** Ana received `inactivity_alert`
- **WHEN** 20.5 seconds pass without `still_here` from her
- **THEN** Ana is expelled from the game

### Requirement: Expulsion on a second zero in the same turn
When a player's counter reaches 0 for the second time within the same turn of theirs, the system SHALL expel them at once instead of sending another alert.

#### Scenario: Stalling after answering
- **GIVEN** a game with timer `none`, Ana answered an alert on her turn and her counter is back at 60 seconds
- **WHEN** 60 more seconds pass on the same turn without a move
- **THEN** Ana is expelled and receives no second `inactivity_alert`

### Requirement: Expulsion instead of a third alert
When a player's counter reaches 0 after they have received 2 alerts in the game, the system SHALL expel them at once instead of sending a third alert. Alerts SHALL count whether or not they were answered.

#### Scenario: Third time out
- **GIVEN** Ana received and answered an alert on two earlier turns of hers
- **WHEN** her counter reaches 0 on a later turn
- **THEN** Ana is expelled and receives no third `inactivity_alert`

### Requirement: What an expulsion does
An expelled player SHALL leave the game as a player who leaves does. The system SHALL send them `removed_for_inactivity` and then close their connection with close code 4000. Every player still in the game SHALL receive `player_removed` with the `player`, then `game_state`, or only `game_over` when one player is left.

#### Scenario: Expelled during their turn
- **GIVEN** Ana, Esteban and Luis are playing, it is Ana's turn and Esteban comes after her
- **WHEN** Ana is expelled
- **THEN** Ana receives `removed_for_inactivity` and her connection is closed with code 4000, Esteban and Luis receive `player_removed` with player "Ana" and then `game_state` with Ana as left and the turn on Esteban

#### Scenario: Expelled off-turn
- **GIVEN** Ana's alert is open during Esteban's turn in a game with Ana, Esteban and Luis
- **WHEN** the alert ends unanswered
- **THEN** Ana is expelled, and it is still Esteban's turn

#### Scenario: Expulsion leaves one player
- **GIVEN** only Ana and Esteban are playing
- **WHEN** Ana is expelled
- **THEN** Ana's connection is closed and Esteban receives `game_over` with reason `last_player` and himself as the winner

### Requirement: Alert on the game screen
On `inactivity_alert`, the client SHALL show a modal alert saying the user will be removed from the game for inactivity, with a countdown from the message's seconds and a focused "I'm here" button. The game screen behind it SHALL ignore input. The alert SHALL stay open across turn changes.

#### Scenario: Alert content
- **WHEN** `inactivity_alert` arrives with seconds 20
- **THEN** the user sees that they will be removed for inactivity, a countdown from 20 seconds and a focused "I'm here" button, and clicking a cell does nothing

### Requirement: Answering on the game screen
Activating "I'm here" SHALL send `still_here` and close the alert. While the alert is open, any other input SHALL NOT close it. On `inactivity_cleared`, an alert still open SHALL close.

#### Scenario: User answers
- **GIVEN** the inactivity alert is open on the game screen
- **WHEN** the user activates "I'm here"
- **THEN** the client sends `still_here` and the alert closes

### Requirement: Expelled user's client
On `removed_for_inactivity`, followed by the connection closing, the client SHALL close any open alert and show the lobby disconnected because the user was removed for inactivity. It SHALL NOT show "Connection lost, you left the game" and SHALL NOT reconnect automatically.

#### Scenario: User is expelled
- **GIVEN** the user is on the game screen with the inactivity alert open
- **WHEN** `removed_for_inactivity` arrives and the connection closes
- **THEN** the alert closes and the user sees the lobby disconnected for removal for inactivity, without the connection-lost notice

### Requirement: Removal notice to the others
On `player_removed`, the client SHALL show "<name> was removed for inactivity" until the next move.

#### Scenario: Others see the removal
- **GIVEN** the user is Esteban
- **WHEN** `player_removed` arrives with player "Ana"
- **THEN** the user sees "Ana was removed for inactivity"
