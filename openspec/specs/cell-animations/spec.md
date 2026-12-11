# cell-animations Specification

## Purpose

Draws every player's attention to each move on the board: the cell just marked and the U just scored play a short animation in the color of the player who made the move.

## Requirements

### Requirement: Marked cell animation
When a game state shows that a cell was marked, the client SHALL play a 2-second animation on that cell in the color of the player who marked it. Every player in the game SHALL see it, not only the one who marked.

#### Scenario: Another player marks a cell
- **GIVEN** Ana (blue) and Esteban (red) are playing and Esteban is looking at the board
- **WHEN** Ana marks (2, 3)
- **THEN** Esteban sees a blue animation on (2, 3) that ends after 2 seconds

#### Scenario: The user marks a cell
- **GIVEN** it is Esteban's (red) turn
- **WHEN** Esteban marks (4, 1)
- **THEN** Esteban sees a red animation on (4, 1) that ends after 2 seconds

### Requirement: Scored U animation
When a game state shows that a player scored a U, the client SHALL play a 3-second animation on the U's 5 cells in that player's color. It SHALL stand out more than the marked cell animation, and its intensity SHALL fade over its duration. Every player in the game SHALL see it.

#### Scenario: A mark scores one U
- **GIVEN** Ana (blue) and Esteban (red) are playing
- **WHEN** Esteban's mark completes exactly one U
- **THEN** Ana and Esteban see a red animation on the U's 5 cells, strongest at first and fading until it ends after 3 seconds

### Requirement: Only the chosen U is animated
When a mark completes several Us, the client SHALL NOT animate any of them while the player chooses. Once the player chooses, only the 5 cells of the chosen U SHALL play the scored U animation; the cells of the other candidates SHALL NOT.

#### Scenario: Choosing between two Us
- **GIVEN** Esteban's mark completed two Us and Esteban is choosing
- **WHEN** Esteban chooses the first candidate
- **THEN** only the cells of the first candidate play the scored U animation, and the cells only in the second candidate play none

#### Scenario: Waiting for a choice
- **GIVEN** Esteban's mark completed two Us
- **WHEN** the board is shown while Esteban is choosing
- **THEN** the marked cell plays the marked cell animation, and no cell plays the scored U animation

### Requirement: The U animation replaces the mark animation
A cell that plays the scored U animation SHALL NOT play the marked cell animation at the same time. If the marked cell animation is still playing when the cell starts the scored U animation, it SHALL stop and the scored U animation SHALL take its place.

#### Scenario: The mark completes a U
- **GIVEN** Esteban marks (1, 2) and the mark completes exactly one U
- **WHEN** the board is shown
- **THEN** (1, 2) plays only the scored U animation, the same as the other 4 cells of the U

#### Scenario: A quick choice
- **GIVEN** Esteban's mark on (1, 2) completed two Us, and its marked cell animation is still playing
- **WHEN** Esteban chooses a U that contains (1, 2)
- **THEN** (1, 2) stops the marked cell animation and plays the scored U animation

### Requirement: Animations keep cells in place
An animation SHALL NOT change the size or position of any cell, nor move the cells around it, at any zoom.

#### Scenario: Neighbors stay in place
- **GIVEN** the board is shown at any zoom
- **WHEN** a U animation plays on 5 cells
- **THEN** every cell on the board keeps its size and position for the whole animation

### Requirement: Animations run to their end
An animation SHALL play for its whole duration, even when other game states arrive meanwhile (a new mark, another U, a turn change, a vote). It SHALL only stop early when the board is no longer shown, for example when the game ends and the winner screen replaces it, or when the user leaves the game.

#### Scenario: A move during an animation
- **GIVEN** Ana's scored U animation started 1 second ago
- **WHEN** Esteban marks another cell
- **THEN** Ana's U animation keeps playing until its 3 seconds are over, without restarting, while Esteban's cell plays its own animation

#### Scenario: The last move ends the game
- **GIVEN** Esteban's mark fills the last empty cell and scores a U
- **WHEN** the client receives `game_over`
- **THEN** the winner screen is shown at once and the animations stop with the board

### Requirement: No animation for a board as it is first shown
The client SHALL only animate changes between two game states it received while the board was shown. The first game state of a game (`game_started`) SHALL NOT play any animation, even if it has a last cell marked or disabled cells.

#### Scenario: Game start
- **WHEN** the client receives `game_started`
- **THEN** no cell plays an animation

### Requirement: Reduced motion
When the user's system asks for reduced motion, the animations SHALL NOT pulse or move. Each SHALL instead show its cells highlighted in the player's color, steady, for the same duration.

#### Scenario: Reduced motion is on
- **GIVEN** Esteban's system asks for reduced motion
- **WHEN** Ana (blue) scores a U
- **THEN** Esteban sees the U's 5 cells highlighted in blue, without pulsing, for 3 seconds
