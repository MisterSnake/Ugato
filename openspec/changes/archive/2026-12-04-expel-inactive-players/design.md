# Design

## Context

See proposal.md for the motivation and specs/ for the required behavior.

- `Match` (`backend/app/games/match.py`) holds the rules of a started game as plain, synchronous code with an injectable `clock`. Player clocks are kept as "seconds left when it last stopped" plus "running since", and every change to the running deadline bumps `clock_epoch`, so a stale timeout can be told apart and ignored.
- `ws.py` keeps one `Table` per started game with the timers that belong to the game rather than to a connection (`vote_timer`, `turn_timer`). `_publish()` sends the update and then calls `_sync_timers()`, which makes the timers match the match state. Expiring timers detach themselves from the table (`_keep_expiring_task`) so a change made meanwhile cannot cancel them halfway.
- `Timing` groups the durations (`vote_seconds`, `timer_modes`, `grace_seconds`), injected through `get_timing`, so tests run with short times.
- A player leaving a started game goes through `ClientSession._quit_match()`, which updates the match, drops the session from the room and publishes. When a connection closes, `ClientSession.close()` calls the same path if the session still has a `PlayingRole`.
- On the frontend, `App.tsx` already has the idle alert (`IdleAlert` + `useIdleDisconnect`), a `reason` on the disconnected `LobbyState`, a game-screen notice that lasts until the next move (`timedOut`), and a `close` handler that treats every non-intentional close as a lost connection.

## Goals / Non-Goals

**Goals:**
- Keep every inactivity rule (running, freezing, resetting, alerts, strikes) in `Match`, testable with a fake clock and no sockets, exactly like the player clocks.
- Reuse the existing timer pattern in `ws.py` (epoch-checked tasks synced after every change) rather than adding a second scheduling style.

**Non-Goals:**
- Showing the inactivity counter to anyone. `game_state` does not carry it. Only the alert's 20 seconds are shown, and only to the player concerned.
- Counting browser input (pointer, keys) as activity during a game. Only moves and `still_here` count.
- Remembering strikes across games or reconnections. Strikes belong to one player in one game.
- Changing the client-side `idle-disconnect` timer.

## Decisions

### 1. The counter lives in `Match`, modelled like a player clock

Per player, `Match` keeps `idle_left` (seconds left when it last stopped), and for the current player `_idle_since` while it runs. It also keeps `alerts_received` per player, an open-alert deadline per player, and the turn serial in which each player last reached 0.

- The counter runs exactly when: the player is the current player, there is no vote, and they have no open alert. A `_sync_idle()` helper called at the end of every state change (mark, choose, propose/settle vote, pass turn, leave, alert opened or answered) starts or stops it, and bumps an `idle_epoch` whenever the running deadline changes.
- A move by the player sets `idle_left` back to 60 before the turn passes (`mark` that ends the turn, `choose` from the player). `expire_clock` (timeout, or auto-choice) passes the turn without touching it, which is what freezes it.
- A `turn_serial` incremented by `_pass_turn()` tells "the same turn" apart. Reaching 0 records the serial, and reaching 0 again with the same serial means expulsion. A vote that fails does not change the turn, so it does not change the serial.
- Why: the clocks already solve "run only in some states, keep the value otherwise, ignore stale deadlines", and the same shape keeps the counter easy to reason about and to test with a fake clock.
- Alternative: computing idle time from timestamps of the last move. Rejected: the freezing across other players' turns and votes would need the whole history.

### 2. Two kinds of deadline, one entry point each

`Match` exposes:

- `inactivity_deadline() -> (epoch, seconds) | None` for the running counter, and `expire_inactivity(epoch) -> Alerted | Expelled | None`, which decides between opening an alert and expelling (second zero in the turn, or 2 alerts already). Like `expire_clock`, it does not check the time and returns None for a stale epoch.
- `alert_deadlines() -> {player: seconds}` for the open alerts, and `expire_alert(player) -> Expelled | None`.
- `answer_alert(player) -> bool`, which closes the open alert, resets the counter to 60 and returns whether there was an alert.

`Expelled` does not change the match by itself: the caller turns it into a leave (decision 4), so the leave rules stay in one place (`Match.leave`).

- Several alerts can be open at once (an alert outlives its turn, and the next player's counter may already be low), so alerts are kept per player rather than as one global deadline.

### 3. Timers in `ws.py`: one for the counter, one per open alert

`Table` gains `idle_timer` (+ `idle_timer_epoch`) and `alert_timers: dict[str, Task]`. `_sync_timers()` gains `_sync_idle_timer()` and `_sync_alert_timers()`, mirroring `_sync_turn_timer()`:

- The counter's timer fires at the exact deadline, with no grace window: the window protects a player's move, and a move cancels the counter anyway.
- An alert's timer fires after `alert_seconds + grace_seconds`, which gives `still_here` the 500 ms grace the specs require.
- Both detach themselves with `_keep_expiring_task()` before acting, like the existing timers.

When the counter and the clock reach 0 together (the usual case for a fully idle player in a timed game), the counter fires first because the clock waits its grace window. The alert opens, then 500 ms later `expire_clock` passes the turn. If the counter expels instead, the leave stops the clock and bumps `clock_epoch`, so the pending turn timeout finds a stale epoch and does nothing.

`Timing` gains `idle_seconds = 60` and `alert_seconds = 20`, passed to `Match` like `vote_seconds`.

### 4. Expelling goes through the expelled player's session

The timer task runs in whichever session scheduled it, but the expulsion acts on another connection. `GameRooms.seats(game)` maps player names to sessions, so the task finds the expelled player's `ClientSession` and calls a new `expel()` on it, which:

1. clears its role and drops it from the room, then applies `Match.leave()` and publishes with the notice `player_removed` (the expelled socket is no longer a seat, so it does not get the notice or the state),
2. sends it `removed_for_inactivity`,
3. closes its WebSocket with code 4000.

Its receive loop then ends and `close()` finds no `PlayingRole`, so it does not leave twice. Sending to an already-dead socket is tolerated as the existing `deliver` and `send_to_each` already do.

- Alternative: closing the socket only and letting the normal disconnect path do the leave. Rejected: the others would get no `player_removed`, and the leave would wait for the close handshake.

### 5. Protocol

- Server to player: `inactivity_alert {seconds: 20}`, `inactivity_cleared`, `removed_for_inactivity`. To the others: `player_removed {player}`, followed by `game_state` (or only `game_over`).
- Client to server: `still_here`, no fields. It is ignored, with no error, when the connection is not playing or has no open alert. A late answer is a normal race, not a client error.
- Close code 4000 ("removed for inactivity") from the private range 4000–4999.

### 6. Frontend: the alert is part of the playing view

- `gameSocket.ts` and `types.ts` gain the four server messages and `stillHere()`.
- The `playing` view gains `inactivityAlert?: { secondsLeft }` (set on `inactivity_alert`, cleared by "I'm here" or `inactivity_cleared`) and `removed?: string` (set on `player_removed`, cleared on the next move like `timedOut`).
- `IdleAlert` becomes configurable (title, countdown text and button label as props) and is reused for the in-game alert ("You'll be removed from the game for inactivity", "I'm here"). `App.tsx` wraps the game screen in `inert` while it is open, as it already does for the idle alert. The countdown uses the existing `useCountdown`.
- On `removed_for_inactivity`, `App.tsx` sets a ref. The `close` handler checks it first: if set, it sets the lobby to `{ status: 'disconnected', reason: 'removed', games: [] }` and the view to home with no notice, and skips `viewAfterConnectionLoss`. `LobbyState.reason` becomes `'idle' | 'removed'`, and `HomeScreen` shows "You were removed from the game for inactivity." for `removed`.
- Why a ref set by the message rather than reading the close code: the message is the documented signal, it always arrives before the close on the same socket, and the existing `FakeWebSocket` needs no close-code support.

## Risks / Trade-offs

- [A thoughtful player in an untimed game is alerted after 60 s of thinking] → Accepted by the requirement. One click answers it, and only a third time without moving costs the seat.
- [A tab in the background throttles the client's countdown] → The server is authoritative. The client may show more seconds than are left, but the expulsion still happens on time, and the lobby then shows why.
- [Counter and clock expiries racing] → Ordered by design (decision 3): the counter fires at the deadline, the clock 500 ms later, and epochs make whichever comes second a no-op if the first changed the state.
- [Expelling from a task that belongs to another session] → The task uses only the table, the room and the target session, like `_expire_vote` already does, and keeps running if the session that scheduled it goes away.
- [An old frontend talking to the new backend during a deploy] → It ignores `inactivity_alert` and is expelled after 80 s on its own turn. Every deployment already ends running games, so the window is negligible.

## Migration Plan

Backend and frontend deploy together with the normal pipeline. No data migration: games live in memory and a deployment ends them. Rolling back means redeploying the previous commit of both apps.
