# Spec Delta

## MODIFIED Requirements

### Requirement: Game screen
On `game_started`, the client SHALL show the game screen: the board, where every empty cell has the same color, a fixed turn bar, the players in turn order with their color and score (players who left marked "(left)"), and a "Leave game" button that sends `leave_game` and returns to the lobby. The "Leave game" button SHALL be disabled while the game state has a preparation. All UI text SHALL be in English.

#### Scenario: Screen after the start
- **WHEN** `game_started` arrives for a 12 x 10 game with Ana first and Esteban second
- **THEN** the user sees a 12 x 10 board of identical empty cells, and the players Ana and Esteban in that order, each with score 0

#### Scenario: Leaving from the game screen
- **WHEN** the user clicks "Leave game"
- **THEN** the client sends `leave_game` and the user is on the lobby with no notice

#### Scenario: No leaving during preparation
- **GIVEN** the game state has a preparation
- **WHEN** the game screen is shown
- **THEN** the "Leave game" button is disabled

## ADDED Requirements

### Requirement: Scores stand apart in the player list
In the game screen's player list, each player's score SHALL be shown apart from their name, in bold and marked with a star icon, so it cannot be mistaken for a clock. Assistive technology SHALL announce it as the player's score.

#### Scenario: Score is marked
- **GIVEN** a game where Esteban has scored 3
- **WHEN** the game screen is shown
- **THEN** Esteban's entry shows his name, then a star and "3" in bold, apart from the name

#### Scenario: Score is announced
- **GIVEN** a game where Esteban has scored 3
- **WHEN** a screen reader reads Esteban's entry
- **THEN** it reads the 3 as his score

### Requirement: Long names shortened in the player list
In the game screen's player list, a name longer than 10 characters SHALL be shown as its first 9 characters followed by "…", 10 characters in all, with the full name available on hover. Names of 10 characters or fewer SHALL be shown in full. Every other place that shows a name SHALL show it in full.

#### Scenario: Long name is shortened
- **GIVEN** a game with the player "estebanmunozga190"
- **WHEN** the game screen is shown
- **THEN** the player list shows "estebanmu…", and hovering it shows "estebanmunozga190"

#### Scenario: Ten characters are shown in full
- **GIVEN** a game with the player "Bandido123"
- **WHEN** the game screen is shown
- **THEN** the player list shows "Bandido123"

#### Scenario: Turn bar keeps the full name
- **GIVEN** a game where it is the turn of "estebanmunozga190", whose color is blue
- **WHEN** the game screen is shown
- **THEN** the turn bar shows "estebanmunozga190 (Blue)"
