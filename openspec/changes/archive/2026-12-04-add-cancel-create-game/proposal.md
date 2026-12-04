# Proposal

## Why

Once a user opens the create-game form, they can't get back to the lobby without creating a game. Their only ways out are losing the connection or being disconnected for inactivity. The join form already has a "Back" button, and the create form should offer the same way out. The form also lets the user press "Create" again while the first request is still in flight. It must not.

## What Changes

- Add a "Cancel" button to the create-game form, next to "Create". Clicking it takes the user back to the lobby on the same connection and sends nothing to the server, the same as "Back" on the join form.
- Track whether a create request is in flight. From a valid submit until the server answers, both "Cancel" and "Create" are disabled, so the user can't submit twice or cancel a game the server is about to create.
- A server error (for example `name_taken`) ends the in-flight state. The form stays open with the error shown and both buttons enabled again. `game_created`, a lost connection and the inactivity disconnect already take the user off the form.
- No server or protocol change: cancelling the form happens only on the client.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `game-creation`: two requirements are added next to "Create-game form", which stays as it is. One adds a "Cancel" action that returns to the lobby without contacting the server. The other disables both form buttons while a submitted `create_game` waits for its answer.

## Impact

- `frontend/src/screens/CreateGameForm.tsx`: "Cancel" button, an `onCancel` callback and a `submitting` prop that disables both buttons. The "Create" button moves into the shared `.actions` row.
- `frontend/src/App.tsx`: the `form` view gains a `submitting` flag. `createGame()` sets it, and `viewAfterServerError` clears it. The `form` screen wires up `onCancel` to return home.
- Tests: `CreateGameForm.test.tsx` and `App.test.tsx`.
- Backend, the WebSocket protocol, `validation.ts` and the deployment are not affected.
