# Tasks

Backend tests run with `./.venv/Scripts/python.exe -m pytest -q` from `backend/`; frontend tests with `npm test` from `frontend/`. Every task is a TDD cycle:
1. Write the failing test and confirm it fails (Red).
2. Write the minimal code that makes it pass (Green).
3. Refactor with the suite green.

## 1. Wait rules in a pure `WaitWatch` (`backend/app/games/waiting.py`)

- [x] 1.1 Red: in a new `backend/tests/test_waiting.py` with a fake clock, write failing tests for:
  - `deadline()` points at the counter's 5 minutes from creation;
  - `expire(epoch)` returns `Alerted` at 0 and `Expired` when the alert plus grace ends;
  - `expire(epoch)` returns None for a stale epoch;
  - the counter does not run while the alert is open;
  - `keep_waiting()` closes the alert, restarts a full 5 minutes and returns True;
  - `keep_waiting()` without an alert returns False and changes nothing;
  - `start_allowed()` is false before the first alert and true from then on, including after `keep_waiting()`.

  Confirm they fail.
- [x] 1.2 Green/Refactor: implement `WaitWatch` (`wait_seconds`, `alert_seconds`, `grace_seconds` and `clock` injected) until 1.1 passes; refactor with the suite green.

## 2. Wait alert, keep waiting and expiry on the server (`backend/app/games/ws.py`, `rooms.py`)

- [x] 2.1 Red: in the WebSocket tests (`TestClient`, `Timing` overridden with short `wait_seconds`, `alert_seconds` and `grace_seconds`), write failing tests that:
  - the host alone receives `wait_alert` with `seconds`, and a joined player receives nothing;
  - joins and leaves do not delay the alert;
  - no alert comes after a cancel, a host disconnect or a fill-up;
  - `keep_waiting` gets `wait_cleared` (also within the grace window), and the next alert comes a full period later;
  - `keep_waiting` without an alert, or from a joined player, gets no reply.

  Confirm they fail.
- [x] 2.2 Green/Refactor: until 2.1 passes, add:
  - `wait_seconds` (300) and the wait alert's `alert_seconds` (60) to `Timing`, kept apart from the inactivity alert's 20 s;
  - `wait` and `wait_timer` to `Room`, created in `GameRooms.open()` and stopped in `close()` and at the start;
  - `_sync_wait_timer()`, `_expire_wait()` and the handling of `keep_waiting`.

  Then refactor with the suite green.
- [x] 2.3 Red: write failing tests that an unanswered alert:
  - sends `game_closed` to the joined players;
  - sends a `games_list` without the game to lobby subscribers;
  - sends `wait_expired` to the host, then closes the host's connection with code 4001;
  - frees the game name.

  Also test that `cancel_game` during the alert gets `game_cancelled` with no `wait_expired` and the connection open, and that a fill-up during the alert starts the game with no `wait_expired`. Confirm they fail.
- [x] 2.4 Green/Refactor: implement the expiry through the host session's `_end_game()`/`_announce_end()` path, then `wait_expired` and a close with `WAIT_EXPIRED = 4001`, until 2.3 passes. Check that the host's own `close()` then does nothing more. Refactor with the suite green.

## 3. Early start on the server

- [x] 3.1 Red: write failing tests that:
  - `start_game` from the host after a wait alert, with 2 or more players, sends `game_updated` showing `maxPlayers` equal to the player count, then `game_started` to every player, then a `games_list` with the game `playing`;
  - `start_game` works both from an open alert and after `keep_waiting`;
  - `start_unavailable` is returned before the first alert, to a joined player, and after the game started;
  - `not_enough_players` is returned to a lone host, and the alert stays open with an unchanged deadline;
  - `start_unavailable` takes precedence over `not_enough_players`.

  Confirm they fail.
- [x] 3.2 Green/Refactor: handle `start_game`: set `game.max_players`, stop the wait timer, and generalise `_start()` to take the deliveries that come before `game_started`. Keep the join start's message order unchanged, so the existing game-play tests stay green. Work until 3.1 passes, then refactor with the suite green.
- [x] 3.3 Document `wait_alert`, `wait_cleared`, `wait_expired`, `keep_waiting`, `start_game`, `start_unavailable`, `not_enough_players`, close code 4001 and a "Waiting timeout" section in `backend/README.md`. Also update its "Before the start" paragraph to mention the early start and the unanswered-alert closure. Verify every new message name and error code appears in `app/games/ws.py` (`grep`).

## 4. Frontend protocol (`src/game/gameSocket.ts`, `src/game/types.ts`)

- [x] 4.1 Red: in `src/game/gameSocket.test.ts`, write failing tests that:
  - the socket emits `wait_alert` (with seconds), `wait_cleared` and `wait_expired`;
  - `keepWaiting()` sends `{"type":"keep_waiting"}`;
  - `startGame()` sends `{"type":"start_game"}`.

  Confirm `npm test -- src/game/gameSocket.test.ts` fails.
- [x] 4.2 Green/Refactor: add the message types, the error codes and the two senders until 4.1 passes; refactor with `npx tsc -b` clean.

## 5. Wait alert component (`src/screens/WaitAlert.tsx`)

- [x] 5.1 Red: in a new `src/screens/WaitAlert.test.tsx`, write failing tests that the alert:
  - shows a countdown from 60, a focused "Keep waiting" and "Cancel game";
  - shows "Start now" only when told there are 2 or more players;
  - calls the matching handler for each button;
  - disables every button while an answer is pending and once the countdown reaches 0;
  - is not dismissed by Escape or a click outside.

  Confirm they fail.
- [x] 5.2 Green/Refactor: build `WaitAlert` on the look of `IdleAlert` and on `useCountdown` until 5.1 passes; refactor with `npm run lint` clean.

## 6. Waiting screen and app state (`src/App.tsx`, `src/screens/WaitingScreen.tsx`, `src/screens/HomeScreen.tsx`)

- [x] 6.1 Red: in `src/screens/WaitingScreen.test.tsx`, write failing tests that the host's waiting screen:
  - has no "Start now" before it is told a start is available;
  - shows "Start now" afterwards;
  - disables it with the hint "At least 2 players are needed" below 2 players;
  - calls the start handler on click and shows the button disabled while pending.

  Also test that a joined player's waiting screen never shows "Start now". Confirm they fail.
- [x] 6.2 Green/Refactor: add the "Start now" action to `WaitingScreen` until 6.1 passes; refactor with the suite green.
- [x] 6.3 Red: in `src/App.test.tsx` with `FakeWebSocket`, write failing tests that:
  - `wait_alert` opens the alert over the waiting screen;
  - "Start now" in the alert follows `game_updated`;
  - "Keep waiting" sends `keep_waiting` and closes the alert, and "Start now" then shows on the waiting screen;
  - "Start now" sends `start_game` once, and `game_started` shows the game screen with the alert gone;
  - a `not_enough_players` error re-enables the alert without "Start now";
  - "Cancel game" in the alert sends `cancel_game` and shows the lobby with no notice;
  - `wait_expired` followed by the close shows "Your game was closed because you did not answer." with "Retry" and a disabled "Create game", and no "Connection lost, the game was removed", even after a refresh;
  - "Retry" then restores the list.

  Confirm they fail.
- [x] 6.4 Green/Refactor: until 6.3 passes, add to `App.tsx`:
  - the wait alert state, `startAvailable` and `startPending`;
  - the `DISCONNECTED_WAIT_EXPIRED` lobby reason, set on `wait_expired` together with `waitingGameFlag.clear()`.

  Add the new message to `HomeScreen`. Refactor with `npm run build` and `npm run lint` clean.

## 7. Integration checks

- [x] 7.1 Run the full backend suite, then `npm test`, `npm run build` and `npm run lint` in `frontend/`. Verify all pass.
- [x] 7.2 With both dev servers and short `Timing` values (or by waiting 5 minutes), check in two browser tabs that:
  - the alert appears for the host only;
  - "Keep waiting" then "Start now" starts a 2-player game from a 3-seat room, and the lobby shows "2 / 2 In progress";
  - an unanswered alert sends the host to the disconnected lobby with the new message and the joined player to the lobby with the game-closed notice.

## Workflow follow-up

- Archive the change after the project's review requirements are satisfied.
- Verify the archived result.
