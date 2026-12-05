# Spec Delta

## MODIFIED Requirements

### Requirement: Counter runs only on the player's own unplayed turn
A player's counter SHALL run only while it is their turn, in the `mark` or `choose` phase, with no vote open, no preparation (as `game-preparation` describes) and no inactivity alert open for them. At every other moment it SHALL keep its value.

#### Scenario: Counter runs on the player's turn
- **GIVEN** a game with timer `none` and it is Ana's turn with her counter at 60 seconds
- **WHEN** 45 seconds pass without a move
- **THEN** Ana's counter is at 15 seconds and Esteban's is still at 60 seconds

#### Scenario: Counter runs in the choose phase
- **GIVEN** a game with timer `none`, it is Ana's turn and her counter is at 50 seconds
- **WHEN** Ana's mark completes 2 Us and 10 seconds pass without a choice
- **THEN** Ana's counter is at 40 seconds

#### Scenario: Own vote freezes the counter
- **GIVEN** it is Esteban's turn and his counter is at 40 seconds
- **WHEN** Esteban proposes ending the game, the vote fails 20 seconds later, and then 5 seconds pass
- **THEN** Esteban's counter is at 35 seconds and it is still his turn

#### Scenario: Voting in another player's vote does not touch the counter
- **GIVEN** Esteban opened a vote on his turn and Ana's counter is at 30 seconds
- **WHEN** Ana votes to keep playing
- **THEN** Ana's counter is still at 30 seconds

#### Scenario: Counter still during preparation
- **GIVEN** a game with timer `none`, Ana first in the turn order, has just started
- **WHEN** the 30 seconds of preparation pass without Ana getting ready
- **THEN** Ana's counter is at 60 seconds when play begins, and she has received no inactivity alert
