# Proposal

## Why

When a game starts, either because its last seat was taken or because the host started it early, the players are thrown straight into play: the first player's clock and inactivity counter start at once, often before they have even noticed the board. Players need a short moment to react before the game really begins.

## What Changes

- Every started game begins with a **preparation phase** of 30 seconds, whatever the reason it started (full room or early start by the host). The server keeps the countdown.
- `game_started` and `game_state` carry a new `preparation` field while the phase lasts: whole seconds left, how many players are ready, how many players are in the game, and whether the viewer is ready. It is `null` once play begins.
- New client message `player_ready`. Each player can declare themselves ready once; it cannot be undone. Every accepted one sends `game_state` to everyone.
- Play begins when the countdown reaches 0 or as soon as every player still in the game is ready, whichever comes first. Everyone receives `game_state` with `preparation` null.
- During preparation no turn clock, choose clock or inactivity counter runs. The first player's clock and inactivity counter start when play begins.
- During preparation `mark_cell`, `choose_u`, `propose_end` and `leave_game` are rejected with a new error code `game_preparing`. **BREAKING** for clients: `leave_game` in a started game is no longer always answered with `game_left`.
- A connection that closes during preparation removes its player as in the rest of the game. The countdown does not restart. If only one player is left, the game ends with no winner: `game_over` with the new reason `abandoned` and empty `winners`.
- The game screen shows an overlay on the board with the countdown, who plays first, an "I am ready" button and an "X/N ready" count. The "Leave game" and "Propose ending" buttons are not usable during preparation.
- The winner screen handles the reason `abandoned`.

## Capabilities

### New Capabilities
- `game-preparation`: the preparation phase at the start of every game: its countdown, readiness, how it ends, what is blocked during it, disconnects during it, and the overlay on the game screen.

### Modified Capabilities
- `game-play`: move, choice and proposal errors gain `game_preparing`; leaving a started game is rejected during preparation; the end of the game and the winner screen gain the reason `abandoned`; the "Leave game" and "Propose ending" buttons are disabled during preparation.
- `turn-timer`: clocks start when play begins instead of when the game starts, and no clock runs during preparation.
- `inactivity-expulsion`: counters do not run during preparation, so no inactivity alert or expulsion can happen then.

## Impact

- Backend: `backend/app/games/match.py` (preparation state, readiness, blocking, the `abandoned` result, the clocks and counters waiting for play), `backend/app/games/ws.py` (the `player_ready` message, the preparation timer task, `leave_game` rejection, the `game_preparing` error), tests in `backend/tests/`.
- Frontend: `src/game/types.ts` and `gameSocket.ts` (new field, message and reason), `src/App.tsx`, `src/screens/GameScreen.tsx` and a new preparation overlay component, `WinnerScreen.tsx`, `errorMessages.ts`, with their tests.
- Docs: `backend/README.md` (WebSocket protocol: new section, message tables, game state, error codes, end reasons).
- No new dependencies, no infrastructure change. Lobby summaries are unchanged: the game is `playing` from its start.
