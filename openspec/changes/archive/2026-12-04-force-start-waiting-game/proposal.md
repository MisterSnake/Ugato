# Proposal

## Why

A game that has not filled up stays open, together with the connections of its host and its joined players, for as long as the host's tab stays open on the waiting room, because `idle-disconnect` deliberately does not track the waiting room. A forgotten waiting room holds those connections forever, and a host whose room is slow to fill has no way to start with the players already there.

## What Changes

- The server counts 5 minutes for every waiting game that has not filled up, starting when the game is created. When they run out, the host alone receives a wait alert that lasts 60 seconds. Players joining or leaving do not restart the 5 minutes.
- The alert offers three answers:
  - **Start now**: available only while the game has 2 or more players.
  - **Keep waiting**: closes the alert and restarts the 5 minutes.
  - **Cancel game**: the existing `cancel_game`. The host's connection stays open.
- If the host does not answer within 60 seconds (plus the usual 500 ms grace window), the server removes the game exactly as a cancel does: the joined players get `game_closed` and the lobby is updated. It then tells the host and closes the host's connection with close code 4001. The host's client shows the lobby disconnected for that reason, with "Retry".
- If the last seat is filled while the alert is open, the game starts as usual and the alert closes.
- A game can now start before it is full: the host may start it with 2 or more players once at least one wait alert has been sent for that game. The waiting screen shows a "Start now" action from then on. A game started early has its `maxPlayers` set to the number of players present, so every summary shows the real number of seats.
- Joined players see nothing new while the host's alert is open.
- New protocol messages:
  - from the server: `wait_alert`, `wait_cleared` and `wait_expired`;
  - from the client: `keep_waiting` and `start_game`;
  - new error codes: `start_unavailable` and `not_enough_players`.

## Capabilities

### New Capabilities

- `waiting-timeout`: the server-side wait counter of a game that has not started, the host's wait alert with its answers and its 60-second limit, starting a game early with the players present, the closing of an unanswered game and of the host's connection, and how the client shows the alert and the "Start now" action.

### Modified Capabilities

- `game-play`: "Game starts when it fills up" now also allows a game to start when its host starts it early, and an early start sets `maxPlayers` to the number of players.
- `game-creation`: the waiting screen shows "Start now" once a wait alert has been sent, and the "Connection lost, the game was removed" notice does not appear when the server closed the connection after an unanswered wait alert.
- `game-lobby`: a new requirement makes the disconnected lobby show its own message when the server closed the connection after an unanswered wait alert.
- `idle-disconnect`: the waiting room stays exempt from the client's input-based timer, and the requirement now says that waiting-room inactivity is handled by `waiting-timeout`.

## Impact

- Backend:
  - `app/games/ws.py`: a per-game wait timer and alert timer for waiting games; the new messages, the early start, the removal of an unanswered game, the server-side close with code 4001; the 5-minute and 60-second durations in `Timing`, so tests can override them.
  - `app/games/models.py`: an early start changes `max_players`.
  - `backend/README.md`: protocol documentation.
- Frontend:
  - `src/game/gameSocket.ts` and `src/game/types.ts`: the new messages, and telling the 4001 close apart from a lost connection.
  - `src/App.tsx`: the alert state, the new disconnected lobby state, and skipping the waiting-game notice.
  - a wait alert that reuses the look of `src/screens/IdleAlert.tsx`.
  - `src/screens/WaitingScreen.tsx`: the "Start now" action.
  - `src/screens/HomeScreen.tsx`: the new message.
- No dependency, infrastructure or deployment changes. Games still live in process memory on a single worker.
