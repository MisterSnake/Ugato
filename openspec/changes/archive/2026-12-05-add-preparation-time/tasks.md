# Tasks

Every task is one TDD cycle: (1) write the failing test and run it to see it fail, (2) write the minimal code that makes it pass, (3) refactor with the suite green. Backend tests run with `./.venv/Scripts/python.exe -m pytest -q` from `backend/`, frontend tests with `npm test` from `frontend/`.

## 1. Preparation state in `Match`

- [x] 1.1 (1) Test that a new `Match` is preparing, that `match_state` has `preparation` with `secondsLeft` 30, `ready` 0, `total` = players, `youReady` false, and that `secondsLeft` rounds up after 12.4 s on a fake clock. (2) Add the preparation deadline and ready set to `Match` and `preparation` to `match_state`. (3) Refactor. Verify: the new tests pass.
- [x] 1.2 (1) Test that during preparation the first player's turn clock and inactivity counter do not run (fake clock advanced 20 s: clocks at the starting time, `clock_deadline()` and `inactivity_deadline()` are `None`). (2) Stop calling `_start_clock()` in `__init__`, make `_idle_runner()` return `None` while preparing, and add `_begin_play()`. (3) Refactor. Verify: the new tests and the existing turn-timer and inactivity tests in `backend/tests/` pass, after updating their game setup to begin play first (one shared helper).
- [x] 1.3 (1) Test `ready(player)`: it counts once, returns `False` on a second call and after play began, and the last ready player begins play (`preparation` null, first player's clock and counter running). (2) Implement `ready`. (3) Refactor. Verify: the new tests pass.
- [x] 1.4 (1) Test `preparation_deadline()` and `expire_preparation(epoch)`: expiring begins play, and a stale epoch does nothing. (2) Implement both. (3) Refactor. Verify: the new tests pass.
- [x] 1.5 (1) Test that `mark`, `choose` and `propose_end` raise `game_preparing` during preparation, before `not_your_turn`, and change nothing. (2) Add the check. (3) Refactor. Verify: the new tests pass.
- [x] 1.6 (1) Test `leave` during preparation: with 3 players and only the leaver not ready, play begins; with 3 players otherwise, `ready`/`total` drop and the deadline is unchanged; with 2 players, the result is `abandoned` with no winners and every score 0. (2) Add the preparation branch to `leave` and `EndReason.ABANDONED`. (3) Refactor. Verify: the new tests pass and `game_over_payload` has reason `abandoned` and `winners` `[]`.

## 2. Protocol in `ws.py`

- [x] 2.1 (1) WebSocket test: filling a game and an early start both send `game_started` with `preparation` (30 s, 0 ready); with `Timing.preparation_seconds` short, everyone then receives `game_state` with `preparation` null and the first player can mark. (2) Add `preparation_seconds` to `Timing`, `preparation_timer` to `Table` and `_sync_preparation_timer` to `_sync_timers`, with no grace window. (3) Refactor. Verify: the new tests and the full backend suite pass, with existing WebSocket tests updated through one shared "begin play" helper.
- [x] 2.2 (1) WebSocket test: `player_ready` sends `game_state` with `ready` 1 of N to everyone; the last one sends `game_state` with `preparation` null; a repeat, one after play began and one outside a game get no reply. (2) Handle `player_ready` in `handle`. (3) Refactor. Verify: the new tests pass.
- [x] 2.3 (1) WebSocket test: `mark_cell`, `choose_u`, `propose_end` and `leave_game` during preparation get `error` `game_preparing`, and the player stays in the game (no `game_left`, nobody gets `game_state`). (2) Reject `leave_game` from a preparing match in `_leave`, and send the `Match` error for the others. (3) Refactor. Verify: the new tests pass.
- [x] 2.4 (1) WebSocket test: a disconnect during preparation with 3 players sends `game_state` (left player listed, `ready`/`total` updated, or `preparation` null when everyone left is ready); with 2 players the other gets `game_over` with reason `abandoned` and `winners` `[]`, the name is free and the lobby is updated. (2) Fix whatever the existing close path misses. (3) Refactor. Verify: the new tests pass.
- [x] 2.5 Update `backend/README.md`: a "Preparation" section, `player_ready` in the client table, `preparation` in the game state, `abandoned` in `game_over` reasons, `game_preparing` in the error lists (including `leave_game`), and the start, turn timer and inactivity sections saying they wait for play. Verify: every message, field and code in the specs appears in the README.

## 3. Client protocol and types

- [x] 3.1 (1) Test in `gameSocket.test.ts` that `ready()` sends `{"type": "player_ready"}` and that a state with `preparation` is passed through typed. (2) Add the `Preparation` type, `preparation` on the game state, `abandoned` to the end reasons and the `ready()` sender. (3) Refactor. Verify: the tests pass and `npm run build` type-checks.
- [x] 3.2 (1) Test in `errorMessages.test.ts` that `game_preparing` has an English message. (2) Add it. (3) Refactor. Verify: the test passes.

## 4. Game screen during preparation

- [x] 4.1 (1) `GameScreen` test with `FakeWebSocket`: after `game_started` with a preparation, the overlay shows "The game starts in 30", "<first> plays first" (or "You play first") and "0/2 ready", and counts down to 27 after 3 s with fake timers. (2) Add `PreparationOverlay` using `useCountdown`. (3) Refactor. Verify: the tests pass.
- [x] 4.2 (1) Test that pressing "I am ready" sends `player_ready` once and shows "Waiting for the others...", that `youReady` true also shows it, and that a state with `ready` 1 shows "1/2 ready". (2) Implement the button and its local flag. (3) Refactor. Verify: the tests pass.
- [x] 4.3 (1) Test that the overlay disappears when a `game_state` with `preparation` null arrives and the turn bar shows the first player's turn. (2) Implement. (3) Refactor. Verify: the test passes.
- [x] 4.4 (1) Test that during preparation "Leave game" and "Propose ending" are disabled, tapping a cell selects nothing and sends nothing, no "Mark" button appears and the turn bar does not say "Your turn!", even for the first player; and that clocks do not count down. (2) Implement in `GameScreen`, `GameBoard`, `TurnText` and `PlayerClock` as needed. (3) Refactor. Verify: the tests pass.

## 5. Winner screen

- [x] 5.1 (1) `WinnerScreen` test: `game_over` with reason `abandoned` and `winners` `[]` shows "No winner", a line saying everyone else left before the game started, and no scores; "Close" returns to the lobby. (2) Implement the branch. (3) Refactor. Verify: the test passes.

## 6. Integration checks

- [x] 6.1 Run the full suites and checks: backend `pytest -q`, frontend `npm test`, `npm run lint` and `npm run build`. Verify: all pass with no warnings added.
- [ ] 6.2 Play it locally with two browsers (backend and `npm run dev`): the overlay appears after a full room and after an early start, both pressing "I am ready" starts play at once, waiting 30 s starts play, and closing one tab during preparation shows the other "No winner". Verify: each case behaves as the specs describe.

## Workflow follow-up

- Archive the change once it is merged and the specs are synced.
