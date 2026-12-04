# Proposal

## Why

A player who stops playing holds up everyone else in the game: in an untimed game their turn never ends, and in a timed game they lose every turn to the clock but keep their seat, costing the others a full clock each round. The existing `idle-disconnect` capability deliberately never touches a game, so nothing frees the seat or the connection of an absent or stalling player.

## What Changes

- Each player of a started game gets an inactivity counter of 60 seconds, kept by the server for the whole game. It runs only on the player's own turn until they move, and it is frozen at every other moment: on the other players' turns, while the player's own end vote is open, and after a turn lost to the clock or a U chosen for them by the server, when it resumes on their next turn from the value it had.
- Any move the player makes (a mark that ends the turn, or a choice) resets the counter to 60 seconds.
- When the counter reaches 0, the server sends that player an inactivity alert lasting 20 seconds. Answering it resets the counter to 60 seconds. The alert runs on its own time: it stays open and counts down even if the turn passes meanwhile.
- The server expels the player when they do not answer the alert within 20 seconds, when their counter reaches 0 a second time in the same turn, or when it reaches 0 after they have already received 2 alerts in the game.
- An expelled player leaves the game exactly as a player who leaves does, receives a removal message and then has their connection closed by the server. Their client shows the lobby disconnected for that reason, with "Retry".
- The other players are told who was removed, and see a notice on the game screen.
- New protocol messages: `inactivity_alert`, `inactivity_cleared`, `removed_for_inactivity` and `player_removed` from the server, and `still_here` from the client.
- **BREAKING** for the documented behavior: `idle-disconnect` no longer claims that nobody is ever removed from a game for inactivity. Its own input-based timer still does not run in the waiting room or on the game screen.

## Capabilities

### New Capabilities

- `inactivity-expulsion`: the server-side inactivity counter of a player in a started game, when it runs, freezes and resets, the inactivity alert and its answer, the expulsion rules, the messages to the expelled player and to the others, and how the client shows the alert and the notices.

### Modified Capabilities

- `idle-disconnect`: its purpose and the "Idle during a game" scenario stop saying a user is never removed from a game for inactivity; in-game inactivity is handed to `inactivity-expulsion`.
- `game-play`: "Leaving a started game" gains expulsion for inactivity as a way of leaving, and "Connection lost during play" does not apply when the server closed the connection after an expulsion.
- `game-lobby`: a new requirement makes the disconnected lobby show "You were removed from the game for inactivity." when the server closed the connection after an expulsion, alongside the existing connection-lost and idle messages.

## Impact

- Backend: `app/games/match.py` (the counter, its freezing and resetting, alerts and strikes, as pure, clock-injected logic), `app/games/ws.py` (a per-game inactivity timer next to the turn and vote timers, the new messages, the expulsion and the server-side close), `app/games/ws.py`'s `Timing` (the 60 s and 20 s durations, overridable in tests), and `backend/README.md` (protocol documentation).
- Frontend: `src/game/gameSocket.ts` and `src/game/types.ts` (new messages, telling an expulsion apart from a lost connection), `src/App.tsx` (alert state, the expelled lobby state), an in-game alert reusing the look of `src/screens/IdleAlert.tsx`, `src/screens/GameScreen.tsx` (the removal notice) and `src/screens/HomeScreen.tsx` (the expulsion message).
- No dependency, infrastructure or deployment changes. Games still live in process memory on a single worker.
