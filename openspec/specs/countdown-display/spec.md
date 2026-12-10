# countdown-display Specification

## Purpose

Keeps every countdown shown on screen at a steady width, so a ticking value never moves the text, buttons or players around it.

## Requirements

### Requirement: Countdowns keep a fixed width
Every countdown the client shows SHALL take the same width for every value it can show while it counts down, so the elements around it do not move as it ticks. This SHALL apply to the player clocks, the choose clock, the vote countdown, the preparation countdown, the wait alert countdown, the idle-disconnect alert countdown and the inactivity alert countdown.

#### Scenario: Player clock crosses 10 seconds
- **GIVEN** a game with timer `fast` and the players Ana, Esteban and Bandido in the player list
- **WHEN** Esteban's running clock goes from "0:10" to "9.9"
- **THEN** Esteban's clock takes the same width as before, and Bandido's entry does not move

#### Scenario: Alert countdown loses a digit
- **GIVEN** the wait alert shows "Closing in 10 s"
- **WHEN** it changes to "Closing in 9 s"
- **THEN** the number takes the same width as before, and the alert's buttons do not move

#### Scenario: Vote countdown loses a digit
- **GIVEN** the voting panel shows "1 of 3 voted, 10 s left"
- **WHEN** it changes to "1 of 3 voted, 9 s left"
- **THEN** the number takes the same width as before

#### Scenario: Preparation countdown loses a digit
- **GIVEN** the preparation overlay shows "The game starts in 10"
- **WHEN** it changes to "The game starts in 9"
- **THEN** the number takes the same width as before, and the lines below it do not move

#### Scenario: Choose clock ticks
- **GIVEN** the turn bar shows "Esteban is choosing a U (5.0)"
- **WHEN** the choose clock goes down to "4.9"
- **THEN** the clock takes the same width as before, and the text after it does not move

### Requirement: A clock keeps its width when it starts or stops
A player clock that starts or stops running SHALL keep the width it had, even though a running clock is shown in a different style.

#### Scenario: Turn passes to the next player
- **GIVEN** a timed game where Ana's clock runs and Esteban's is stopped, both showing "0:30"
- **WHEN** the turn passes and Esteban's clock starts running while Ana's stops
- **THEN** neither clock changes width, and no entry in the player list moves
