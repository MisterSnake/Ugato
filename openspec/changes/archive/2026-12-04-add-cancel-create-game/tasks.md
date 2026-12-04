# Tasks

All commands run from `frontend/`. Each task follows Red-Green-Refactor: write the failing test and run it to see it fail, write the minimal code that passes it, then refactor with the suite green.

## 1. Cancel button on the create-game form

- [x] 1.1 "Cancel" calls `onCancel` and nothing is submitted. (1) Red: in `CreateGameForm.test.tsx`, render the form with `onCancel` and `onSubmit` mocks, click "Cancel", and expect `onCancel` called once and `onSubmit` not called. (2) Green: add the `onCancel` prop and an `.actions` row with a `type="button"` ghost "Cancel" before the "Create" submit button. (3) Refactor: remove the `form-submit` class and its CSS rules (`.form-submit`, `.form-card:has(.form-submit)`) from `index.css`. Verify with `npm test -- src/screens/CreateGameForm.test.tsx`.
- [x] 1.2 App's Cancel returns to the lobby without sending anything. (1) Red: in `App.test.tsx`, open the form, click "Cancel", and expect the lobby with the current games, an enabled "Create game", no notice, and nothing sent after `subscribe_lobby`. (2) Green: pass `onCancel={() => setView({ screen: 'home' })}` to `CreateGameForm`. (3) Refactor: extract a shared go-home handler with Join's `onBack` if that reads better. Verify with `npm test -- src/App.test.tsx`.
- [x] 1.3 Cancel after a server error still goes home. (1) Red: in `App.test.tsx`, submit, have the server reply `error` `name_taken`, click "Cancel", and expect the lobby with nothing more sent. (2) Green: only if needed. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.
- [x] 1.4 The form starts empty after cancelling. (1) Red: in `App.test.tsx`, type a name and game name, click "Cancel", click "Create game", and expect empty fields and defaults (2 players, 8 x 8, "No timer"). (2) Green: only if needed, since the form remounts. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.

## 2. Lock both buttons while `create_game` is in flight

- [x] 2.1 The form disables both buttons and ignores submits while `submitting`. (1) Red: in `CreateGameForm.test.tsx`, render a valid form with `submitting`, and expect "Create" and "Cancel" disabled. Pressing Enter in a field must not call `onSubmit`. Without `submitting`, both are enabled. (2) Green: add the `submitting?: boolean` prop, set `disabled={submitting}` on both buttons, and return early in `handleSubmit` while submitting. (3) Refactor. Verify with `npm test -- src/screens/CreateGameForm.test.tsx`.
- [x] 2.2 App sets `submitting` on a valid submit, and only one `create_game` is sent. (1) Red: in `App.test.tsx`, submit a valid form and expect one `create_game`, "Create" and "Cancel" disabled, and no second `create_game` after clicking "Create" again. (2) Green: add `submitting?: boolean` to the `form` view, set it in `createGame()` with a functional update limited to the `form` screen, and pass it to `CreateGameForm`. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.
- [x] 2.3 An invalid form doesn't lock the buttons. (1) Red: in `App.test.tsx`, submit with an empty name, and expect nothing sent and both buttons enabled. (2) Green: only if needed. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.
- [x] 2.4 A server error unlocks the buttons. (1) Red: in `App.test.tsx`, submit, have the server reply `error` `gameName` `name_taken`, and expect the error on the game name field with both buttons enabled. (2) Green: make `viewAfterServerError`'s `form` branch return `{ screen: 'form', serverError }`, without `submitting`. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.
- [x] 2.5 Leaving the form while submitting. (1) Red: in `App.test.tsx`, submit and then (a) have the server reply `game_created`, expecting the waiting screen, or (b) close the connection, expecting the disconnected lobby with "Retry". (2) Green: only if needed. (3) Refactor. Verify with `npm test -- src/App.test.tsx`.

## 3. Integration checks

- [x] 3.1 Verify the whole frontend: `npm test`, `npm run lint` and `npm run build` all pass.
- [x] 3.2 Run the app with `npm run dev` and the backend dev server. Check that "Cancel" and "Create" sit side by side, the layout fits on a phone-width viewport, and both buttons look disabled between submit and the waiting screen.
