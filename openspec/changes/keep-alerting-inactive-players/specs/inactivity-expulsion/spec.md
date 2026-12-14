# Spec Delta

## MODIFIED Requirements

### Requirement: Inactivity alert
When a player's counter reaches 0, the system SHALL, unless an expulsion rule applies, send that player alone `inactivity_alert` with `seconds` 20. The alert SHALL last 20 seconds whatever happens to the turn meanwhile. How many alerts the player received earlier in the game SHALL NOT matter.

#### Scenario: Alert on an untimed turn
- **GIVEN** a game with timer `none`, it is Ana's turn, her counter is at 60 seconds and she has received no alert
- **WHEN** 60 seconds pass without a move
- **THEN** only Ana receives `inactivity_alert` with seconds 20

#### Scenario: Alert outlives the turn
- **GIVEN** a game with timer `slow`, it is Ana's turn with her clock and her counter both at 60 seconds
- **WHEN** 60 seconds pass without a move
- **THEN** Ana receives `inactivity_alert`, then loses the turn to the clock, and the alert keeps counting down on Esteban's turn

#### Scenario: Alert after earlier alerts
- **GIVEN** Ana received and answered an alert on two earlier turns of hers
- **WHEN** her counter reaches 0 on a later turn
- **THEN** Ana receives `inactivity_alert` with seconds 20 and stays in the game

## REMOVED Requirements

### Requirement: Expulsion instead of a third alert
**Reason**: Expelling a player who answered every earlier alert, with no warning on a later turn, is confusing. An absent player is already removed when an alert ends unanswered, and stalling within one turn is still covered by "Expulsion on a second zero in the same turn".
**Migration**: None. A player whose counter reaches 0 on a new turn now receives `inactivity_alert` as usual; the messages are unchanged.
