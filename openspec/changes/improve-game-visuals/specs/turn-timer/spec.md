# Spec Delta

## ADDED Requirements

### Requirement: Player clocks marked with an icon
In a timed game, each player's clock in the game screen's player list SHALL be marked with a clock icon, so it is told apart from the score next to it. Assistive technology SHALL announce it as the player's remaining time.

#### Scenario: Clock is marked
- **GIVEN** a game with timer `normal`
- **WHEN** the game screen is shown
- **THEN** each player's entry shows a clock icon before their time "0:30", after their score

#### Scenario: Untimed game shows no clock icon
- **WHEN** a game with timer `none` starts
- **THEN** no player's entry shows a clock icon
