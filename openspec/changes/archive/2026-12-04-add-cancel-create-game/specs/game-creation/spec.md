# Spec Delta

## ADDED Requirements

### Requirement: Cancel the create-game form
The create-game form SHALL show a "Cancel" button next to its "Create" button. Clicking "Cancel" SHALL return the user to the lobby over the same connection, discard what was entered, and send no message to the server. All UI text SHALL be in English.

#### Scenario: Cancel returns to the lobby
- **GIVEN** the user is on the create-game form and has not submitted it
- **WHEN** the user clicks "Cancel"
- **THEN** the user sees the lobby with the current list of open games and an enabled "Create game" button, with no notice
- **AND** no message is sent to the server and no new connection is opened

#### Scenario: Cancel after a server error
- **GIVEN** the server replied `error` with field `gameName` and code `name_taken` to the user's `create_game`
- **WHEN** the user clicks "Cancel"
- **THEN** the user returns to the lobby and no message is sent to the server

#### Scenario: Form starts empty after cancelling
- **GIVEN** the user entered values in the create-game form and clicked "Cancel"
- **WHEN** the user clicks "Create game" again
- **THEN** the form shows its defaults and an empty name and game name

### Requirement: Create-game form buttons locked while submitting
From the moment a valid create-game form sends `create_game` until the server answers, the form SHALL disable both its "Create" and "Cancel" buttons, so the request can be neither repeated nor cancelled. An `error` reply SHALL end the lock: the form SHALL stay open with the error shown and both buttons enabled.

#### Scenario: Buttons disabled after submit
- **GIVEN** the create-game form is valid
- **WHEN** the user submits it
- **THEN** the client sends `create_game` once, and the "Create" and "Cancel" buttons are disabled

#### Scenario: No second request while submitting
- **GIVEN** the user submitted the create-game form and no reply has arrived
- **WHEN** the user tries to click "Create" again
- **THEN** no further `create_game` is sent

#### Scenario: Invalid form does not lock the buttons
- **GIVEN** the create-game form fails a client-side rule
- **WHEN** the user tries to submit it
- **THEN** no message is sent and both buttons stay enabled

#### Scenario: Server error unlocks the buttons
- **GIVEN** the user submitted the create-game form and the buttons are disabled
- **WHEN** the server replies `error` with field `gameName` and code `name_taken`
- **THEN** the form stays open with the error on the game name field, and the "Create" and "Cancel" buttons are enabled

#### Scenario: Game created while submitting
- **GIVEN** the user submitted the create-game form and the buttons are disabled
- **WHEN** the server replies `game_created`
- **THEN** the user sees the waiting screen

#### Scenario: Connection lost while submitting
- **GIVEN** the user submitted the create-game form and the buttons are disabled
- **WHEN** the connection to the server is lost
- **THEN** the user returns to the lobby in its disconnected state with a "Retry" button
