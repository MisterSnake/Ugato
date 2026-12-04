# Tasks

## 1. Inactivity timing rules (`src/game/idleTimer.ts`)

- [x] 1.1 Write failing tests in `src/game/idleTimer.test.ts`: the phase is `idle` before 60 s since the last activity, `warning` with 20 seconds left at exactly 60 s, counts down in whole seconds (rounded up), and is `expired` at 80 s or later, including far past it (a hidden tab waking up). Run `npm test -- src/game/idleTimer.test.ts` and confirm it fails (Red).
- [x] 1.2 Implement `IDLE_MS`, `WARNING_MS` and the pure phase function with the minimal code needed, and confirm `npm test -- src/game/idleTimer.test.ts` passes (Green).
- [x] 1.3 Refactor names and comments (in English) while keeping `npm test -- src/game/idleTimer.test.ts` green.

## 2. Inactivity alert component (`src/screens/IdleAlert.tsx`)

- [x] 2.1 Write failing tests in `src/screens/IdleAlert.test.tsx`: it renders an `alertdialog` that says the user will be disconnected for inactivity, shows the seconds left it is given, has a "Stay connected" button that has focus on mount, and calls `onStay` when that button is clicked. Confirm with `npm test -- src/screens/IdleAlert.test.tsx` that it fails (Red).
- [x] 2.2 Implement the component and its backdrop styles in `src/index.css`, and confirm `npm test -- src/screens/IdleAlert.test.tsx` passes (Green).
- [x] 2.3 Refactor while keeping the test file green.

## 3. Inactivity hook (`src/screens/useIdleDisconnect.ts`)

- [x] 3.1 Write failing tests in `src/screens/useIdleDisconnect.test.tsx` (`renderHook` + fake timers): while enabled, the alert opens after 60 s; `pointerdown`, `keydown`, `touchstart`, `wheel` and `scroll` restart the period; `pointermove` does not; input while the alert is open does not close it or stop the countdown; `stayConnected` closes it and starts a new 60 s; `onExpire` fires once at 80 s; disabling stops the timer and closes an open alert without calling `onExpire`; re-enabling starts a full period. Confirm it fails (Red).
- [x] 3.2 Implement the hook (listeners on `window` in the capture phase, a ref timestamp, an interval only while enabled, effect cleanup) and confirm `npm test -- src/screens/useIdleDisconnect.test.tsx` passes (Green).
- [x] 3.3 Refactor while keeping the test file green, and confirm `npm run lint` reports no `rules-of-hooks` errors.

## 4. Lobby disconnected for inactivity (`HomeScreen`)

- [x] 4.1 Write failing tests in `src/screens/HomeScreen.test.tsx`: a `disconnected` lobby with `reason: 'idle'` shows "You were disconnected for inactivity.", not "Can't reach the server.", with "Retry" and a disabled "Create game"; a `disconnected` lobby without a reason still shows "Can't reach the server.". Confirm it fails (Red).
- [x] 4.2 Add the optional `reason?: 'idle'` to `LobbyState` in `src/game/types.ts` and render the message in `HomeScreen`, and confirm `npm test -- src/screens/HomeScreen.test.tsx` passes (Green).
- [x] 4.3 Refactor while keeping the test file green.

## 5. Wiring in `App.tsx`

- [x] 5.1 Write failing tests in `src/App.test.tsx` (with `FakeWebSocket` and fake timers) for the screens covered: after the first `games_list`, the alert appears after 60 s idle on the lobby, the create-game form, the join form and the winner screen, but not in the waiting room or on the game screen; entering the winner screen starts a fresh 60 s; a server move into the waiting room or game screen closes an open alert. Confirm it fails (Red).
- [x] 5.2 Compute `enabled` from `lobby.status === 'ready'` and the covered screens, render `IdleAlert` with the current screen made `inert` behind it, and confirm those tests pass (Green).
- [x] 5.3 Write failing `App.test.tsx` tests for the disconnect: with no reaction for 20 s, the socket is closed on purpose, the alert closes and the lobby shows "You were disconnected for inactivity." with "Retry"; no new socket is opened afterwards; Retry opens one, and after its `games_list` a new period starts; "Stay connected" keeps the socket open. Confirm they fail (Red).
- [x] 5.4 Implement the expiry handler (close the socket, clear `socketRef`, set the lobby to `{ status: 'disconnected', reason: 'idle', games: [] }`, go home), and confirm those tests pass (Green).
- [x] 5.5 Write failing `App.test.tsx` tests for the connection rules: no alert while "Loading games..." or while the lobby shows "Can't reach the server."; an unexpected close during the 60 s cancels the period; an unexpected close while the alert is open closes it and shows "Can't reach the server.", not the inactivity message. Confirm they fail (Red), make them pass (Green), then refactor `App.tsx` while keeping `npm test` green.

## 6. Integration check

- [x] 6.1 Run `npm test`, `npm run lint` and `npm run build` in `frontend/`, and confirm all pass with no type errors.
- [x] 6.2 Using the dev servers (`uvicorn` and `npm run dev`), check by hand: idle on the lobby for 60 s shows the alert with a live countdown; "Stay connected" keeps the list live; letting it run out shows the inactivity message, and Retry restores the list; a tab sitting in a waiting room for over 80 s stays in the game.
