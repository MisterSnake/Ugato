# Spec Delta

## MODIFIED Requirements

### Requirement: Clocks start with the game
When a timed game starts, every player's clock SHALL be set to the mode's starting time. The first player's clock SHALL start running when play begins, at the end of the preparation that `game-preparation` describes, not when the game starts.

#### Scenario: First player's clock runs
- **GIVEN** a game with timer `normal`, players Ana and Esteban, Ana first in the turn order
- **WHEN** play begins and 4 seconds pass
- **THEN** Ana's clock shows 26 seconds and Esteban's shows 30

#### Scenario: Clocks wait for the preparation
- **GIVEN** a game with timer `normal`, players Ana and Esteban, Ana first in the turn order
- **WHEN** the game starts and 20 seconds of preparation pass
- **THEN** Ana's and Esteban's clocks both show 30 seconds

### Requirement: Clock runs only on the player's own mark phase
A player's clock SHALL run only while it is their turn, in the `mark` phase, with no vote open and no preparation. At every other moment it SHALL keep its value.

#### Scenario: Other players' clocks stay still
- **GIVEN** a game with timer `normal` and it is Ana's turn
- **WHEN** 5 seconds pass
- **THEN** Ana's clock has gone down by 5 seconds and Esteban's has not changed

#### Scenario: Clock still during preparation
- **GIVEN** a game with timer `fast`, Ana first in the turn order, still in preparation
- **WHEN** 15 seconds pass
- **THEN** Ana has not lost her turn and her clock shows 10 seconds

### Requirement: Clocks on the game screen
In a timed game, the game screen SHALL show each player's remaining time next to their score, and the current player's time counting down while their clock runs. Times of 10 seconds or more SHALL be shown as "m:ss" and times under 10 seconds with tenths, as "s.t".

#### Scenario: Times are formatted
- **GIVEN** a game with timer `slow`
- **WHEN** a `game_state` arrives with clocks Ana 75000 and Esteban 9400
- **THEN** the player list shows "1:15" for Ana and "9.4" for Esteban

#### Scenario: Frozen clock does not count down
- **GIVEN** a vote is open on Esteban's turn and his clock shows "0:21"
- **WHEN** 5 seconds pass
- **THEN** Esteban's clock still shows "0:21"

#### Scenario: Untimed game shows no clocks
- **WHEN** a game with timer `none` starts
- **THEN** the game screen shows no clock

#### Scenario: Clock does not count down during preparation
- **GIVEN** a game with timer `normal` is in preparation and Ana, first in the turn order, shows "0:30"
- **WHEN** 5 seconds pass
- **THEN** Ana's clock still shows "0:30"
