# Spec Delta

## MODIFIED Requirements

### Requirement: Move errors
The system SHALL reject an invalid move without changing the game, replying `error` with the first matching code in this order: `game_not_started` (not in a started game), `game_preparing` (the game is in preparation), `not_your_turn`, `vote_pending` (a vote is open), `choice_pending` (a `mark_cell` while the turn is in the `choose` phase), `cell_out_of_bounds` (missing, non-integer or out-of-range `row` or `col`), then `cell_taken` (the cell is not empty).

#### Scenario: Out of turn
- **GIVEN** it is Esteban's turn
- **WHEN** Ana sends `mark_cell`
- **THEN** Ana receives `error` with code `not_your_turn` and nobody receives `game_state`

#### Scenario: Cell already owned
- **GIVEN** cell (2, 3) is owned by Ana and it is Esteban's turn
- **WHEN** Esteban sends `mark_cell` with row 2 and col 3
- **THEN** Esteban receives `error` with code `cell_taken` and it is still his turn

#### Scenario: Disabled cell
- **GIVEN** cell (2, 3) is disabled and it is Esteban's turn
- **WHEN** Esteban sends `mark_cell` with row 2 and col 3
- **THEN** Esteban receives `error` with code `cell_taken`

#### Scenario: Outside the board
- **GIVEN** the board is 12 x 10 and it is Esteban's turn
- **WHEN** Esteban sends `mark_cell` with row 10 and col 0
- **THEN** Esteban receives `error` with code `cell_out_of_bounds`

#### Scenario: Waiting room move
- **GIVEN** a client is in a game that has not started
- **WHEN** it sends `mark_cell`
- **THEN** it receives `error` with code `game_not_started`

#### Scenario: Mark during a choice
- **GIVEN** it is Esteban's turn and he must choose a U
- **WHEN** Esteban sends `mark_cell`
- **THEN** Esteban receives `error` with code `choice_pending`

#### Scenario: Mark during a vote
- **GIVEN** it is Esteban's turn and he proposed ending the game
- **WHEN** Esteban sends `mark_cell` with an empty cell
- **THEN** Esteban receives `error` with code `vote_pending` and the cell stays empty

#### Scenario: Out of turn during preparation
- **GIVEN** Esteban is first in the turn order and the game is in preparation
- **WHEN** Ana sends `mark_cell`
- **THEN** Ana receives `error` with code `game_preparing`

### Requirement: Choice errors
The system SHALL reject a `choose_u` without changing the game, replying `error` with the first matching code in this order: `game_not_started`, `game_preparing` (the game is in preparation), `not_your_turn`, `vote_pending` (a vote is open), `no_choice_pending` (the turn is in the `mark` phase), then `invalid_choice` (missing, non-integer or out-of-range `index`).

#### Scenario: Nothing to choose
- **GIVEN** it is Esteban's turn in the `mark` phase
- **WHEN** Esteban sends `choose_u` with index 0
- **THEN** Esteban receives `error` with code `no_choice_pending`

#### Scenario: Index out of range
- **GIVEN** Esteban must choose between 2 candidates
- **WHEN** Esteban sends `choose_u` with index 2
- **THEN** Esteban receives `error` with code `invalid_choice` and must still choose

#### Scenario: Choice during a vote
- **GIVEN** it is Esteban's turn and he proposed ending the game
- **WHEN** Esteban sends `choose_u` with index 0
- **THEN** Esteban receives `error` with code `vote_pending`

#### Scenario: Choice during preparation
- **GIVEN** the game is in preparation
- **WHEN** Esteban sends `choose_u` with index 0
- **THEN** Esteban receives `error` with code `game_preparing`

### Requirement: Proposal errors
The system SHALL reject a `propose_end` without changing the game, replying `error` with the first matching code in this order: `game_not_started`, `game_preparing` (the game is in preparation), `not_your_turn`, `vote_pending` (a vote is open), `choice_pending` (the turn is in the `choose` phase), then `no_proposals_left` (the player has 0 attempts).

#### Scenario: Out of turn
- **GIVEN** it is Esteban's turn
- **WHEN** Ana sends `propose_end`
- **THEN** Ana receives `error` with code `not_your_turn` and no vote is open

#### Scenario: While choosing a U
- **GIVEN** it is Esteban's turn and he must choose a U
- **WHEN** Esteban sends `propose_end`
- **THEN** Esteban receives `error` with code `choice_pending`

#### Scenario: No attempts left
- **GIVEN** it is Esteban's turn and he has 0 attempts left
- **WHEN** Esteban sends `propose_end`
- **THEN** Esteban receives `error` with code `no_proposals_left`

#### Scenario: Vote already open
- **GIVEN** Esteban has proposed ending the game and the vote is open
- **WHEN** Esteban sends `propose_end` again
- **THEN** Esteban receives `error` with code `vote_pending`

#### Scenario: Proposal during preparation
- **GIVEN** Esteban is first in the turn order and the game is in preparation
- **WHEN** Esteban sends `propose_end`
- **THEN** Esteban receives `error` with code `game_preparing` and no vote is open

### Requirement: Leaving a started game
A player, host included, SHALL leave a started game by sending `leave_game` (except during preparation, as `game-preparation` describes), when their connection closes, or when the server expels them for inactivity as `inactivity-expulsion` describes. They SHALL be confirmed with `game_left` when they sent `leave_game`, and their connection SHALL then be free to create or join another game. Everyone still in the game SHALL receive `game_state` showing them as left.

#### Scenario: Player leaves mid-game
- **GIVEN** Esteban, Ana and Luis are playing
- **WHEN** Luis sends `leave_game`
- **THEN** Luis receives `game_left`, and Esteban and Ana receive `game_state` listing Luis as left

#### Scenario: Host disconnects mid-game
- **GIVEN** Esteban created the game and is playing with Ana and Luis
- **WHEN** Esteban's connection closes
- **THEN** the game continues for Ana and Luis, and neither receives `game_closed`

#### Scenario: Player expelled mid-game
- **GIVEN** Esteban, Ana and Luis are playing
- **WHEN** the server expels Luis for inactivity
- **THEN** Luis does not receive `game_left`, and Esteban and Ana receive `player_removed` and then `game_state` listing Luis as left

#### Scenario: Leave rejected during preparation
- **GIVEN** Esteban, Ana and Luis are in preparation
- **WHEN** Luis sends `leave_game`
- **THEN** Luis receives `error` with code `game_preparing`, and nobody receives `game_state`

### Requirement: Last player standing wins
When a player leaves a started game after its preparation and exactly one player is still in it, the system SHALL end the game at once with that player as the only winner, whatever the scores. During preparation the game is abandoned instead, as `game-preparation` describes.

#### Scenario: Everyone else leaves
- **GIVEN** Esteban has 0 points and Ana has 3
- **WHEN** Ana leaves
- **THEN** the game ends and Esteban is the only winner

#### Scenario: Disconnect during preparation has no winner
- **GIVEN** Esteban and Ana are in preparation
- **WHEN** Ana's connection closes
- **THEN** the game ends with no winner and reason `abandoned`

### Requirement: End of the game
When a game ends, the system SHALL send `game_over` to every player still in it, with the winners, every player's final score, the reason (`board_full`, `last_player`, `vote` or `abandoned`) and the final board. It SHALL then remove the game, freeing its name, and those connections SHALL no longer be in any game.

#### Scenario: Game removed after the end
- **GIVEN** "Partida 1" has just ended
- **WHEN** a client sends `create_game` with game name "Partida 1"
- **THEN** the game is created

#### Scenario: Players are free after the end
- **GIVEN** Ana received `game_over`
- **WHEN** Ana sends a valid `join_game`
- **THEN** she joins the game

#### Scenario: Game ended by vote
- **GIVEN** Esteban and Ana are playing and Esteban proposed ending the game
- **WHEN** Ana votes to end
- **THEN** Esteban and Ana receive `game_over` with reason `vote`

### Requirement: Game screen
On `game_started`, the client SHALL show the game screen: the board, where every empty cell has the same color, a fixed turn bar, the players in turn order with their color and score (players who left marked "(left)"), and a "Leave game" button that sends `leave_game` and returns to the lobby. The "Leave game" button SHALL be disabled while the game state has a preparation. All UI text SHALL be in English.

#### Scenario: Screen after the start
- **WHEN** `game_started` arrives for a 12 x 10 game with Ana first and Esteban second
- **THEN** the user sees a 12 x 10 board of identical empty cells, and the players "Ana 0" and "Esteban 0" in that order

#### Scenario: Leaving from the game screen
- **WHEN** the user clicks "Leave game"
- **THEN** the client sends `leave_game` and the user is on the lobby with no notice

#### Scenario: No leaving during preparation
- **GIVEN** the game state has a preparation
- **WHEN** the game screen is shown
- **THEN** the "Leave game" button is disabled

### Requirement: Winner screen
On `game_over`, the client SHALL show a winner screen: "You win!" when the user is the only winner, "<name> wins!" for another single winner, or "Draw between <names>" for several, plus every player's final score. For `last_player` it SHALL say everyone else left. For `vote` it SHALL say the players voted to end the game. For `abandoned` it SHALL show "No winner" and say everyone else left before the game started, with no scores. Its "Close" button SHALL return to the lobby.

#### Scenario: Another player wins
- **GIVEN** the user is Ana
- **WHEN** `game_over` arrives with winners `["Esteban"]` and reason `board_full`
- **THEN** the user sees "Esteban wins!" and the final scores

#### Scenario: Draw
- **WHEN** `game_over` arrives with winners Esteban and Ana
- **THEN** the user sees "Draw between Esteban and Ana"

#### Scenario: Ended by vote
- **GIVEN** the user is Ana
- **WHEN** `game_over` arrives with winners `["Esteban"]` and reason `vote`
- **THEN** the user sees "Esteban wins!", a line saying the players voted to end the game, and the final scores

#### Scenario: Abandoned before the start
- **GIVEN** the user is Esteban
- **WHEN** `game_over` arrives with winners `[]` and reason `abandoned`
- **THEN** the user sees "No winner", a line saying everyone else left before the game started, and no scores

#### Scenario: Closing returns to the lobby
- **GIVEN** the winner screen is shown
- **WHEN** the user clicks "Close"
- **THEN** the user is on the lobby, which shows the current list of games, and no message is sent to the server

### Requirement: Propose button
The turn bar SHALL show a "Propose ending (n left)" button, where n is the user's attempts left, except while the "Mark" button is shown. It SHALL be enabled only on the user's own turn, in the `mark` phase, with no vote open, no preparation and at least 1 attempt left. Pressing it SHALL send `propose_end`.

#### Scenario: Proposing from the turn bar
- **GIVEN** it is the user's turn in the `mark` phase and they have 2 attempts left
- **WHEN** the user presses "Propose ending (2 left)"
- **THEN** the client sends `propose_end`

#### Scenario: Button disabled out of turn
- **GIVEN** it is not the user's turn
- **WHEN** the game screen is shown
- **THEN** the "Propose ending" button is disabled

#### Scenario: Hidden while a cell is selected
- **GIVEN** it is the user's turn
- **WHEN** the user taps an empty cell with a finger
- **THEN** the "Mark" button is shown and the "Propose ending" button is not

#### Scenario: Back when the selection is cleared
- **GIVEN** a cell is selected
- **WHEN** the user taps that cell again
- **THEN** the "Mark" button is gone and the "Propose ending" button is shown

#### Scenario: Button disabled during preparation
- **GIVEN** the user is first in the turn order and the game state has a preparation
- **WHEN** the game screen is shown
- **THEN** the "Propose ending" button is disabled
