# Design

## Context

- `App.tsx` is the screen state machine. The `form` view is `{ screen: 'form'; serverError?: ServerError }`. `createGame()` sends `create_game` over the shared socket. `game_created` enters the waiting room and `viewAfterServerError` puts an error on the form. `viewAfterConnectionLoss` sends `form` to `home`, and the idle disconnect does the same.
- `CreateGameForm` has a single "Create" button with the `.btn .btn-large .form-submit` classes. CSS hangs it across the card's bottom edge. `JoinGameForm` instead puts a ghost "Back" and a "Join" in an `.actions` row and receives `onBack` from `App`.
- A global `button:disabled` rule already styles disabled buttons.
- The server always answers a `create_game` with `game_created` or `error` (see the `game-creation` spec).

## Goals / Non-Goals

**Goals:**
- Keep the "submitting" state in one place that every reply already passes through.
- Leave the form a presentational component: it gets its state and callbacks as props, the same as `JoinGameForm`.

**Non-Goals:**
- No client-side timeout for a missing reply. Every way out is already handled.
- The late `game_joined` that can follow "Back" on the join form isn't covered here.
- No confirmation dialog before discarding the form's contents.

## Decisions

### `submitting` lives in App's `form` view, not in the form's local state

The `form` view becomes `{ screen: 'form'; serverError?: ServerError; submitting?: boolean }`.
- `createGame()` sends `create_game` and sets `submitting: true`, using a functional `setView` update that only touches a `form` view.
- `viewAfterServerError`'s `form` branch returns `{ screen: 'form', serverError }`, which drops `submitting`.
- `game_created`, the connection loss and the idle disconnect replace the view entirely, so nothing is left behind.

*Alternative: a `useState` flag in `CreateGameForm`, set in `handleSubmit`.* The form would then need an effect on `serverError` to clear it. That effect wouldn't fire if two identical errors arrived as the same object. It would also split a protocol-level state (a request is waiting for its answer) between the form and App. App already sees every reply, so the flag belongs there.

`createGame()` is only called after the form passes client-side validation, so an invalid submit never sets the flag.

### The form gets `submitting` and `onCancel` props

`CreateGameForm` adds `onCancel: () => void` and `submitting?: boolean`, and passes `disabled={submitting}` to both buttons. A disabled submit button doesn't stop the form from submitting with Enter in a field, so `handleSubmit` also returns early while `submitting` is set. The spec says no second `create_game` is sent, whatever the input method.

`App` passes `onCancel={() => setView({ screen: 'home' })}`, the same handler Join's `onBack` uses. Nothing is sent, the lobby is already live on the socket, and the form remounts with defaults next time.

### Layout: the join form's `.actions` row

The form ends with `<div className="actions">` holding a `type="button"` ghost "Cancel" followed by the `type="submit"` "Create" button. The `form-submit` hanging button and its CSS (`.form-submit`, `.form-card:has(.form-submit)`) are removed, since only this form uses them. `btn-large` stays because other screens use it. This makes the two forms consistent and reuses the existing styles.

*Alternative: keep the hanging "Create" and add Cancel as a text link above it.* That keeps the current look but adds a third button pattern. It also makes the disabled state harder to read on a link.

## Risks / Trade-offs

- [The server never answers while the socket stays open, so the buttons stay disabled] → The server always answers `create_game`. A broken connection is caught by the socket's `close` handler, and the idle disconnect still applies on the `form` screen.
- [The create form loses its hanging "Create" button look] → It's accepted for consistency with the join form, and the styles are already tested in the app.
- [A server error arrives after the user left the form] → This can't happen through Cancel, which is disabled while submitting. `viewAfterServerError` already drops errors on any other screen.

## Migration Plan

Frontend only. It ships with the normal deploy, and rolling back means reverting the commit. No protocol or backend change.
