# Tasks

Backend tests run with `./.venv/Scripts/python.exe -m pytest -q` from `backend/`; frontend tests with `npm test` from `frontend/`. Every task is a TDD cycle: write the failing test and confirm it fails (Red), write the minimal code to pass (Green), then refactor with the suite green.

## 1. Inactivity counter in `Match` (`backend/app/games/match.py`)

- [x] 1.1 Red: in `backend/tests/` (a new `test_match_inactivity.py`, fake clock), write failing tests that the counter starts at 60 s for every player in every timer mode, runs only for the current player in the `mark` and `choose` phases, freezes on the other players' turns and while the player's own vote is open (resuming from the same value after a failed vote), and is not touched by voting in another player's vote. Confirm they fail.
- [x] 1.2 Green/Refactor: add `idle_left`, `_idle_since`, `idle_epoch`, `turn_serial` and the `_sync_idle()` helper called after every state change, with `idle_seconds` injected like `vote_seconds`, until 1.1 passes; then refactor with the suite green.
- [x] 1.3 Red: write failing tests that a player's own mark that ends the turn and their own `choose_u` reset the counter to 60 s (also after an alert that turn), and that a turn lost to the clock or a U chosen by the server leaves it frozen and resumes it on the next turn (`fast` mode: 60 → 50 after a timeout, 46 after 4 s of the next turn). Confirm they fail.
- [x] 1.4 Green/Refactor: reset in `mark`/`choose` from the player, leave `expire_clock` untouched for the counter, until 1.3 passes; refactor with the suite green.

## 2. Alerts and expulsion rules in `Match`

- [x] 2.1 Red: write failing tests for `inactivity_deadline()` and `expire_inactivity(epoch)`: the deadline matches the counter, a stale epoch returns None, reaching 0 returns `Alerted` and counts one alert, the counter stops while the alert is open, a second zero with the same `turn_serial` returns `Expelled`, and reaching 0 with 2 alerts already received returns `Expelled`. Confirm they fail.
- [x] 2.2 Green/Refactor: implement the per-player alert state, alert counts and the decision in `expire_inactivity` until 2.1 passes; refactor with the suite green.
- [x] 2.3 Red: write failing tests for `alert_deadlines()`, `expire_alert(player)` and `answer_alert(player)`: an alert survives a turn change (including a timeout of the same player), answering resets the counter to 60 s (frozen if off-turn) and returns True, answering without an open alert returns False and changes nothing, an unanswered alert returns `Expelled`, and several players can have open alerts at once. Confirm they fail.
- [x] 2.4 Green/Refactor: implement until 2.3 passes; refactor with the suite green.

## 3. Server timers, messages and expulsion (`backend/app/games/ws.py`)

- [x] 3.1 Red: in the WebSocket tests (`TestClient`, `Timing` overridden with short `idle_seconds`, `alert_seconds` and `grace_seconds`), write failing tests that an idle current player alone receives `inactivity_alert` with `seconds`, that `still_here` gets `inactivity_cleared` (also within the grace window after the alert ends), and that `still_here` with no open alert, or from a connection not in a game, gets no reply. Confirm they fail.
- [x] 3.2 Green/Refactor: add `idle_seconds`/`alert_seconds` to `Timing`, `idle_timer`/`alert_timers` to `Table`, `_sync_idle_timer()` and `_sync_alert_timers()` to `_sync_timers()`, and handle `still_here`, until 3.1 passes; refactor with the suite green.
- [x] 3.3 Red: write failing tests for the expulsion: an unanswered alert, a second zero in the same turn, and a third zero in the game each make the expelled player receive `removed_for_inactivity` and a close with code 4000, and make the others receive `player_removed` then `game_state` with the player as left; an expulsion off-turn keeps the turn where it was; an expulsion leaving one player sends only `game_over` with `last_player`; a timed game where counter and clock reach 0 together sends `inactivity_alert` and then `turn_timed_out`; the lobby gets a fresh `games_list`. Confirm they fail.
- [x] 3.4 Green/Refactor: add `ClientSession.expel()` (drop from room, `Match.leave`, publish with `player_removed`, send `removed_for_inactivity`, close with 4000) and call it from the alert and counter timers through `GameRooms.seats()`, until 3.3 passes; check that the closed session's `close()` does not leave twice; refactor with the suite green.
- [x] 3.5 Document `still_here`, `inactivity_alert`, `inactivity_cleared`, `removed_for_inactivity`, `player_removed`, close code 4000 and an "Inactivity" section in `backend/README.md`, and verify every message name in it matches the code (`grep` the new types in `app/games/ws.py`).

## 4. Frontend protocol (`src/game/gameSocket.ts`, `src/game/types.ts`)

- [x] 4.1 Red: in `src/game/gameSocket.test.ts`, write failing tests that the socket emits `inactivity_alert` (with seconds), `inactivity_cleared`, `removed_for_inactivity` and `player_removed` (with player), and that `stillHere()` sends `{"type":"still_here"}`. Confirm `npm test -- src/game/gameSocket.test.ts` fails.
- [x] 4.2 Green/Refactor: add the message types and `stillHere()` until it passes; refactor with `npx tsc -b` clean.

## 5. Alert component reuse (`src/screens/IdleAlert.tsx`)

- [x] 5.1 Red: in `src/screens/IdleAlert.test.tsx`, write failing tests that the alert renders a given title, countdown text and button label, keeps the focused button and calls its handler, while the existing idle texts stay the defaults. Confirm it fails.
- [x] 5.2 Green/Refactor: make the texts props with the current ones as defaults until the test file passes; refactor with the existing `App.test.tsx` idle tests still green.

## 6. Game screen wiring (`src/App.tsx`, `src/screens/GameScreen.tsx`)

- [x] 6.1 Red: in `src/App.test.tsx` (`FakeWebSocket`, fake timers), write failing tests that `inactivity_alert` on the game screen shows the alert ("You'll be removed from the game for inactivity", a countdown from 20, a focused "I'm here" button) with the board ignoring clicks; "I'm here" sends `still_here` and closes it; `inactivity_cleared` closes it; it stays open when a `game_state` changes the turn. Confirm they fail.
- [x] 6.2 Green/Refactor: add `inactivityAlert` to the `playing` view, render the configured `IdleAlert` with the game screen `inert` behind it, until 6.1 passes; refactor with the suite green.
- [x] 6.3 Red: write failing tests that `player_removed` with "Ana" shows "Ana was removed for inactivity" on the game screen until the next move. Confirm they fail.
- [x] 6.4 Green/Refactor: add `removed` to the `playing` view, cleared like `timedOut`, and render it in `GameScreen`, until 6.3 passes; refactor with the suite green.

## 7. Expelled user's lobby (`src/App.tsx`, `src/screens/HomeScreen.tsx`)

- [x] 7.1 Red: in `src/screens/HomeScreen.test.tsx`, write failing tests that a `disconnected` lobby with `reason: 'removed'` shows "You were removed from the game for inactivity." with "Retry" and a disabled "Create game", not "Can't reach the server.". Confirm they fail.
- [x] 7.2 Green/Refactor: widen `LobbyState.reason` to `'idle' | 'removed'` and render the message until 7.1 passes; refactor with the suite green.
- [x] 7.3 Red: in `src/App.test.tsx`, write failing tests that `removed_for_inactivity` followed by the socket closing closes an open alert, shows the lobby with the removal message and without "Connection lost, you left the game", opens no new socket, and that Retry then restores the list; and that a plain close during play still shows the connection-lost notice. Confirm they fail.
- [x] 7.4 Green/Refactor: set a ref on `removed_for_inactivity` and check it first in the `close` handler, until 7.3 passes; refactor with the suite green.

## 8. Integration check

- [x] 8.1 Run `./.venv/Scripts/python.exe -m pytest -q` in `backend/` and `npm test`, `npm run lint` and `npm run build` in `frontend/`, and confirm all pass.
- [x] 8.2 With the dev servers and two browser windows, check by hand: in an untimed game, idling 60 s on one's turn shows the alert, "I'm here" keeps the seat, and ignoring it removes the player (lobby shows the removal message, the other window shows the notice and the winner screen); in a `fast` game, a fully idle player loses 6 turns and is alerted on the 6th.

## Workflow follow-up

- At archive, update the `## Purpose` of `openspec/specs/idle-disconnect/spec.md`, which still says the capability works "without ever removing anyone from a game": it should say in-game inactivity is handled by `inactivity-expulsion`.
