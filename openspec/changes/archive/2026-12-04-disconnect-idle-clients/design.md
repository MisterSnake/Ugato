# Design

## Context

See proposal.md for the motivation and specs/ for the required behavior.

- One `GameSocket` per tab is opened when the app loads and kept in `socketRef` in `src/App.tsx`. The app's screen is `view.screen` (`home`, `form`, `join`, `waiting`, `playing`, `finished`), and the connection state is `lobby.status` (`connecting`, `ready`, `disconnected`).
- `lobby.status` becomes `ready` only once the first `games_list` arrives. Both `connect()` and `retry()` subscribe right away, so `ready` already means "connected and working".
- `GameSocket.close()` marks the close as intentional, and the `close` handler in `App.tsx` returns early for intentional closes. Today that is only used on unmount.
- `HomeScreen` renders a `disconnected` lobby as "Can't reach the server." + "Retry".
- Tests run on jsdom with Vitest. `vi.useFakeTimers()` also fakes `Date.now()`.

## Goals / Non-Goals

**Goals:**
- Keep the timing rules in a small, pure module that can be tested without React or a socket.
- Keep `App.tsx` responsible for which screens are covered and for what a disconnect does, as it already is for every other screen transition.

**Non-Goals:**
- Any server-side idle detection or timeout.
- Saving the form's contents across an idle disconnect. The form is lost, as with any other connection loss.
- Tracking activity across several tabs: each tab has its own connection and its own timer.

## Decisions

### 1. The timer is computed from timestamps, not counted ticks

A pure function in `src/game/idleTimer.ts` takes the time of the last activity and the current time and returns the phase: `idle` (with ms until the alert), `warning` (with seconds left) or `expired`. The constants `IDLE_MS = 60_000` and `WARNING_MS = 20_000` live there.

A hook `useIdleDisconnect({ enabled, onExpire })` in `src/screens/` keeps the last-activity timestamp in a ref, ticks a short interval while enabled (like `useCountdown`), and returns `{ alertOpen, secondsLeft, stayConnected }`.

- Why: browsers throttle timers in hidden tabs, so counting ticks would drift. Comparing against `Date.now()` means a tab hidden for 5 minutes sees `expired` on its first tick after waking and disconnects right away, without the alert flashing.
- Alternative: a chain of `setTimeout(60 s)` then `setTimeout(20 s)`. Simpler, but it drifts in throttled tabs and makes the countdown display a separate concern.

### 2. "Enabled" is decided in App.tsx

`enabled = lobby.status === 'ready' && ['home', 'form', 'join', 'finished'].includes(view.screen)`.

When `enabled` turns true, the hook resets the last-activity time to now, which starts a full period. When it turns false, it stops ticking and closes the alert. This one condition covers several cases from the specs: an exempt screen, a server move into waiting or playing, a connection still connecting, and a lost connection. The alert therefore can never appear while disconnected.

- Alternative: add an `open` event to `GameSocket`. It isn't needed, because `ready` is the stronger signal and already exists.

### 3. Activity is listened to on `window`, in the capture phase

The hook adds passive listeners for `pointerdown`, `keydown`, `touchstart`, `wheel` and `scroll` on `window` with `capture: true`. Capture is needed for `scroll`, which does not bubble from scrolling elements. The listeners only update the timestamp while the alert is closed, so input during the alert is ignored, as the specs require. `pointermove` is left out on purpose.

### 4. The alert is a modal overlay, and the screen behind it is inert

The new component `src/screens/IdleAlert.tsx` renders a `div` with `role="alertdialog"`, `aria-modal="true"` and a labelled title, over a full-page backdrop. It contains the countdown text and a "Stay connected" button that is focused on mount. While it is open, `App.tsx` wraps the current screen in an element with the `inert` attribute, so clicks and Tab cannot reach the screen behind it.

- Why not the native `<dialog>` with `showModal()`: jsdom's support for it is incomplete, and the app has no dialog pattern yet. A plain element with `inert` gives the same blocking and is easy to test.

### 5. The idle disconnect reuses the disconnected lobby, with a reason

`LobbyState` gains an optional `reason?: 'idle'` for the `disconnected` status. On expiry, `App.tsx`:
1. calls `socketRef.current?.close()` (intentional, so the existing `close` handler ignores it),
2. sets `socketRef.current = null`, clears `waitingGameFlag`, and sets the lobby to `{ status: 'disconnected', reason: 'idle', games: [] }`,
3. sets the view to `{ screen: 'home' }`.

`HomeScreen` shows "You were disconnected for inactivity." instead of "Can't reach the server." when `reason === 'idle'`. "Retry" and the disabled "Create game" are unchanged. An unexpected close keeps setting the plain `DISCONNECTED` state, which has no reason, so a real connection loss is never reported as inactivity.

- Alternative: a home `notice` on top of "Can't reach the server.". Rejected: it would show two contradicting messages at once.

## Risks / Trade-offs

- [The server moves the user to a waiting room just as the alert expires] → The `enabled` check runs on the same render as the view change, so the hook stops before it fires `onExpire`. A test covers "moved into a game while the alert is open".
- [Fake timers and `useEffectEvent`/StrictMode double effects in tests] → The pure `idleTimer` module carries most of the timing tests. The App tests only check the wiring (alert shown, button, expiry, exempt screens, disconnected cases).
- [A user reading the list without touching anything is disconnected after 80 s] → Accepted. That is the purpose of the feature, and Retry brings the list back in one click.
- [`inert` is not available in old browsers] → In those, the backdrop still blocks pointer input. Only keyboard focus could leak, which is acceptable.

## Migration Plan

Frontend only, deployed with the normal pipeline. No data or protocol migration. Rolling back means reverting the frontend build.
