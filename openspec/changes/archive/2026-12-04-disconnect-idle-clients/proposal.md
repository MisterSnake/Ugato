# Proposal

## Why

Every open tab holds a WebSocket to the backend for as long as it stays open, even when nobody is using it. Idle connections take server resources for nothing and keep the single Container Apps replica awake, so it cannot scale to zero. The client should release connections that are not being used, without ever costing a user their seat in a game.

## What Changes

- The client tracks user inactivity on the screens where the user is not seated in a game: the lobby list, the create-game form, the join form and the winner screen. The waiting room and the game screen are exempt.
- After 1 minute without user input (pointer, keyboard, touch, scroll or wheel), the client shows a modal alert saying the user will be disconnected, with a 20-second countdown and a "Stay connected" button.
- Only that button keeps the connection; it closes the alert and restarts the inactivity period. Other input while the alert is open does not count.
- When the countdown runs out, the client closes its connection on purpose and returns to the lobby, which shows that the user was disconnected for inactivity and offers "Retry".
- The inactivity period and the alert only exist while the connection is live: while disconnected or still connecting the alert never appears, and losing the connection cancels the period and closes an open alert, falling back to the normal connection-lost behavior.
- No server changes: no new messages and no server-side timeout.

## Capabilities

### New Capabilities

- `idle-disconnect`: the client's inactivity period, which screens it covers, what counts as activity, the warning alert and its countdown, and the deliberate disconnect when the user does not react.

### Modified Capabilities

- `game-lobby`: "Disconnected lobby with manual retry" changes so a lobby disconnected for inactivity says so instead of "Can't reach the server.", while keeping "Retry" and the rule of no automatic reconnection.

## Impact

- Frontend only: `src/App.tsx` (screen state, the deliberate close and the disconnected lobby's reason), `src/screens/HomeScreen.tsx` (the inactivity message), a new alert component in `src/screens/`, and a new inactivity timer module in `src/game/` with its tests.
- No backend, API, protocol, dependency or infrastructure changes. A server restart or network loss still ends in the existing "Can't reach the server." state.
