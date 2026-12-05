# Design

## Context

See proposal.md for the motivation and specs/ for the required behavior.

- A waiting game is a `Game` with `match is None`, a `Room` in `GameRooms` (`app/games/rooms.py`) holding its host and joined connections, and a host session whose role is `HostRole(game)`. The room lives exactly as long as the waiting game: `GameRooms.close()` on cancel or on the host's disconnect, and it is kept (minus the host, if they leave) once the game starts.
- Timers today exist only for started games. They are on `Table` (`vote_timer`, `turn_timer`, `idle_timer`, `alert_timers`), they are epoch-checked against state kept in the pure, clock-injected `Match`, and they detach themselves with `_keep_expiring_task()` before acting.
- `Timing` groups the durations, injected through `get_timing`, so tests run with short times. `grace_seconds` (500 ms) already exists.
- `ClientSession._join()` calls `_start(game)` when the last seat is taken. `_start()` builds the `Match` from `game.players` and sends `game_joined` to the joiner, `game_updated` to the others and then `game_started`.
- On the client, an expulsion is recognised from the `removed_for_inactivity` message that comes before the close, not from the close code. `App.tsx` then sets `DISCONNECTED_REMOVED` and clears `waitingGameFlag`.

## Goals / Non-Goals

**Goals:**
- Keep the wait rules (counter, alert, whether an early start is allowed) in a small pure class with an injected clock, testable without sockets, like `Match`.
- Reuse the started-game timer pattern (epoch-checked tasks that detach themselves before acting) rather than adding another scheduling style.
- Make an early start go through the same `_start()` path as a full game, so the start message order and the timers stay identical.

**Non-Goals:**
- Telling joined players anything about the host's alert.
- Making the 5 minutes or the 60 seconds configurable per game or through settings. They are `Timing` fields for tests only.
- Changing what happens to joined players' connections. After `game_closed` they are on the lobby, where `idle-disconnect` already covers them.

## Decisions

### 1. A pure `WaitWatch` per waiting game, kept on its `Room`

A new pure class, for example `WaitWatch` in `app/games/waiting.py`, takes `wait_seconds`, `alert_seconds` and a `clock`, and keeps:
- `wait_left` / `running_since` for the counter;
- `alert_until` (or None) for the open alert;
- `alerted` (whether at least one alert was sent);
- an `epoch` bumped whenever the next deadline changes.

It exposes:
- `deadline() -> (epoch, seconds) | None`: the next thing to act on, either the counter reaching 0 or the alert (plus grace) ending.
- `expire(epoch) -> Alerted | Expired | None`: opens the alert when the counter reached 0, reports `Expired` when the alert ended, and returns None for a stale epoch.
- `keep_waiting() -> bool`: closes the alert, restarts the counter at 5 minutes, and returns whether there was an alert. Since the grace is folded into the alert deadline, a late answer simply finds the alert still open.
- `start_allowed() -> bool`: true once `alerted`.

The `Room` gets a `wait: WaitWatch` and a `wait_timer: Task | None`, created in `GameRooms.open()` and stopped in `close()` and when the game starts.

- Why on the `Room`: the room already has exactly the lifetime of a waiting game, it is reached from both the host's session and the joining sessions, and it is torn down on every path that ends a waiting game. `HostRole` is frozen and only reachable from the host.
- Alternative: an asyncio task on the host's `ClientSession`. Rejected: a fill-up started by a joiner's session would then have to reach into the host's session to stop it, and the session ends paths are already busy.
- Alternative: storing timestamps on `Game`. Rejected: `Game` is the data model shared with validation and the registry, and the timer is not part of a game's data.

### 2. One timer task per waiting game, synced after every change

`ClientSession._sync_wait_timer(room)` cancels any pending task and, if `room.wait.deadline()` is not None, starts one that sleeps until it and then calls `_expire_wait(room, epoch)`. It is called after `_create()`, after `keep_waiting`, and after a rejected `start_game`. The task detaches itself with `_keep_expiring_task()` before acting, like the started-game timers.

`_expire_wait()` acts on what `expire(epoch)` returns:
- `Alerted`: send `wait_alert {seconds}` to the host and sync again, so the alert's end is scheduled.
- `Expired`: remove the game through the same `_end_game()` and `_announce_end()` path a cancel uses, which sends `game_closed` and updates the lobby. Then send `wait_expired` to the host and close the host's socket with `WAIT_EXPIRED = 4001`.

Because the removal is done by the timer task rather than by the host's session, the host session's `_role` must be cleared by the same code. `_end_game()` already clears it when it runs on the host session, so the timer calls the host session's method (`room.host`).

When the host's connection closes as a result, `close()` finds no role and does nothing more.

### 3. Early start reuses `_start()`

`start_game` is handled by the host session:
1. It checks, with no await in between:
   - is this the host of a waiting game, and is `room.wait.start_allowed()` true? If not, `start_unavailable`;
   - does the game have at least 2 players? If not, `not_enough_players`.
2. It sets `game.max_players = len(game.players)`, stops the wait timer and calls the shared start path.

`_start()` currently assumes "this session filled the game" (it sends `game_joined` to `self`). It is generalised to take the deliveries that come before `game_started`: for a join it stays `game_joined` to the joiner plus `game_updated` to the others; for an early start it is `game_updated` to everyone (so all clients see the final `maxPlayers` before `game_started`). After the start, `_broadcast_lobby()` runs as it does for a join.

A fill-up by `_join()` also stops the wait timer, which drops any open alert with no message, as the spec requires.

### 4. Messages and the close code

| Direction | Message | Fields |
|---|---|---|
| server to host | `wait_alert` | `seconds` (60) |
| server to host | `wait_cleared` | |
| server to host | `wait_expired` | |
| host to server | `keep_waiting` | |
| host to server | `start_game` | |

Errors: `start_unavailable` and `not_enough_players` (no `field`).

Close code `4001`, next to `REMOVED_FOR_INACTIVITY = 4000`.

`wait_alert` carries no `canStart`: the client already knows the roster from `game_updated` and works it out from `players.length >= 2`, and the server re-checks on `start_game` anyway. This keeps a single source of truth on the client, the roster, and needs no extra message when a player joins or leaves during the alert.

### 5. Client

- `gameSocket.ts` / `types.ts`: the new message types, `keepWaiting()` and `startGame()` senders.
- `App.tsx`:
  - waiting-screen state gains `waitAlert: { endsAt } | null`, `startAvailable: boolean` (set on the first `wait_alert`, kept for the rest of the wait) and `startPending: boolean`;
  - `wait_expired` sets the lobby to a new `DISCONNECTED_WAIT_EXPIRED` reason and clears `waitingGameFlag` before the close arrives, mirroring `removed_for_inactivity`;
  - `game_started` clears the alert;
  - an `error` with `not_enough_players` / `start_unavailable` clears `startPending`.
- A new `WaitAlert` component reuses the look of `IdleAlert`: modal, countdown (via the existing `useCountdown`), "Keep waiting" focused on open, no dismissal by Escape or clicking outside, and buttons disabled while a request is pending or after the countdown reaches 0.
- `WaitingScreen.tsx`: a "Start now" button when `startAvailable`, disabled with the hint "At least 2 players are needed" below 2 players. Only the host's waiting screen gets it.
- `HomeScreen.tsx`: the message "Your game was closed because you did not answer." for the new reason.

## Risks / Trade-offs

- [`start_game` and the last join race: both try to start the game] → Both run on the event loop with no await between their checks and `_start()`. Whichever runs second finds `game.match` set and gets `start_unavailable` (start) or `game_full` / `game_started` behaviour (join), as today.
- [The timer removes the game while the host's own message is in flight] → The grace window is part of the alert deadline, so an answer arriving up to 500 ms late is still handled. Anything later finds no game: `keep_waiting` gets no reply, `start_game` gets `start_unavailable`, `cancel_game` gets `game_cancelled`, and the socket is closing anyway.
- [Lowering `maxPlayers` at start could confuse a joiner whose `join_game` crosses the start] → They get the same error as joining any started game. No change.
- [A background tab may show a countdown that is off by a few seconds] → The server is the only judge. The client countdown is only a display and never sends anything at 0.
- [Every deployment already ends games] → Timers are in memory like everything else. A restart drops waiting games and their timers together.

## Migration Plan

Deploy as usual: backend and frontend from the same push to `main`. An old frontend that receives `wait_alert` would ignore it and its host would be disconnected after 6 minutes. Since both are deployed together and every deployment ends games anyway, no transition handling is needed. Rollback is a revert.
