# Design

## Context

See proposal.md for the motivation and specs/ for the behavior.

- `Match` (`backend/app/games/match.py`) owns all game rules and every time-based state as plain data: the turn clock (`_start_clock`, `clock_deadline`, `expire_clock`), the inactivity counter (`_idle_runner`, `_sync_idle`, kept in line by the `_syncs_idle` decorator) and votes. It never sleeps: it exposes deadlines with an epoch, and acts on `expire_*(epoch)` calls.
- `ClientSession` (`backend/app/games/ws.py`) turns those deadlines into asyncio tasks in `_sync_timers`, which runs after every change, and turns results into messages through `_publish`. All durations come from `Timing`, which tests override.
- Today `Match.__init__` starts the first clock and the first inactivity counter at once, so play begins the moment `game_started` is sent.
- The client renders whatever the last `game_state` says. Countdowns (votes, clocks) are drawn locally from a server value received with the state.

## Goals / Non-Goals

**Goals:**
- Keep the preparation inside `Match`, with the same deadline/epoch pattern as the other timers, so it is tested without asyncio.
- Reuse the existing leave path (`Match.leave`, `_quit_match`) for disconnects during preparation.

**Non-Goals:**
- No reconnecting: a dropped connection is still gone for good.
- No configuration of the 30 seconds per game. It is a constant, injectable through `Timing` for tests.
- No change to lobby summaries or to the waiting room.

## Decisions

### 1. Preparation is a state of `Match`, not a step before it

`Match` gets a preparation deadline and the set of ready players. While it is set:
- `_idle_runner()` returns `None`, so no inactivity counter runs, exactly as during a vote.
- `__init__` does not call `_start_clock()`. A new `_begin_play()` clears the preparation, calls `_start_clock()` and lets `_syncs_idle` start the first counter.
- `mark`, `choose` and `propose_end` raise `game_preparing` right after the "not started" check and before `not_your_turn`, matching the order in the specs.

*Alternative considered:* keep the `Match` unchanged and create it only when preparation ends, with `ws.py` holding a pre-game state. Rejected: the board and turn order must be shown during preparation, so the state would have to be built twice, and disconnects during preparation would need their own leave logic.

### 2. API of the preparation on `Match`

- `ready(player) -> bool`: adds the player to the ready set. Returns `False` (and changes nothing) outside preparation or when already ready, so `ws.py` sends no reply. When every remaining player is ready it calls `_begin_play()`.
- `preparation_deadline() -> tuple[int, float] | None` and `expire_preparation(epoch)`: same shape as `clock_deadline` / `expire_clock`. Expiring calls `_begin_play()`.
- `preparing` property, for `ws.py` and the state.
- `match_state` adds `preparation`: `{secondsLeft, ready, total, youReady}` or `None`. `secondsLeft` is rounded up like the vote's. `ready` counts only remaining players.

### 3. Leaving during preparation

`Match.leave` gets a preparation branch before the current logic: it removes the player from the ready set; with one player left it sets `MatchResult([], EndReason.ABANDONED)`; otherwise, if every remaining player is ready, it calls `_begin_play()`. No clock is running, so nothing else needs stopping. The turn order is not reshuffled: the left player is skipped as usual, which `current_player` already does.

`ws.py` `_leave` rejects `leave_game` from a `PlayingRole` whose match is preparing with `error` `game_preparing`, before calling `_quit_match`. A closed connection still goes through `close()` → `_quit_match`, unchanged, so the end (`game_over`) and the update (`game_state`) to the others come from the existing code.

*Alternative considered:* a separate "abandoned" message instead of `game_over`. Rejected: `game_over` already removes the game, frees the connections and leads the client to the winner screen; only the reason and empty winners are new.

### 4. Preparation timer in `ws.py`

`Timing` gets `preparation_seconds` (default 30). `_sync_timers` gets `_sync_preparation_timer`, a copy of `_sync_turn_timer`'s pattern on `preparation_deadline()`, with a `preparation_timer` on `Table`. **No grace window**: it exists so a player's answer that arrives just late is accepted, and a late `player_ready` changes nothing once play has begun. On expiry the task calls `expire_preparation(epoch)` and `_publish(game, table, None)`, which sends `game_state` and syncs the turn and inactivity timers.

`player_ready` is a new case in `handle`, routed like `still_here`: no reply when there is no started game or `ready` returns `False`, otherwise `_publish`.

### 5. Client

- `types.ts`: `Preparation` type, `preparation` on the game state, `abandoned` in the end reasons. `gameSocket.ts`: a `ready()` sender. `errorMessages.ts`: text for `game_preparing` (it should not be reachable from the UI).
- New `PreparationOverlay` component on top of the board, fed by `state.preparation`, the turn order and `me`. It counts down locally from `secondsLeft`, with the existing `useCountdown` hook, restarting on each new state.
- The "I am ready" button hides as soon as it is pressed (local flag), without waiting for the server, so it cannot be pressed twice. The flag is also true when `youReady` is true. It resets when a new preparation starts, which in practice only happens in a new game.
- `GameScreen`: "Leave game" and "Propose ending" disabled while `preparation` is set; the board does not select cells and `TurnText` does not say "Your turn!".
- `WinnerScreen`: the `abandoned` branch ("No winner", the line, no scores).

## Risks / Trade-offs

- [Local countdown drifts from the server] → It restarts from `secondsLeft` on every state, and play only begins when the server's `game_state` arrives, so drift only affects the digits shown, by well under a second.
- [`leave_game` in a started game is no longer always answered by `game_left`] → Only during preparation, and the client disables the button then. Documented in `backend/README.md`.
- [A player who disconnects during preparation ends a two-player game with no winner, which the other player may find abrupt] → The winner screen explains it; this was chosen on purpose over a `last_player` win.
- [Tests that start a game and play at once all break] → Backend test helpers get a way to skip the preparation (for example, every player sends `player_ready`, or `Timing.preparation_seconds` set to 0 where play can begin at once). Choose one helper and use it everywhere.

## Migration Plan

Frontend and backend are deployed together by `deploy.yml` on every push to `main`. Every deployment already ends the games in progress, so no game outlives the protocol change. Rollback is redeploying the previous commit.
