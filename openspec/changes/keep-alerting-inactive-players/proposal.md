# Proposal

## Why

A player whose inactivity counter reaches 0 after they have already received 2 alerts in the game is expelled at once, with no alert, even if they answered both earlier alerts and are still at the screen. Being removed without warning on a later turn is confusing, and it is not needed: an absent player is already removed when they leave an alert unanswered.

## What Changes

- Remove the expulsion instead of a third alert: every time a player's counter reaches 0 on a new turn of theirs, they get an `inactivity_alert`, however many alerts they received before.
- Stop counting the alerts a player receives in a game, since nothing else uses that count.
- Unchanged: a player is still expelled when an alert ends unanswered, and when their counter reaches 0 a second time within the same turn.
- No protocol change: the messages and their payloads stay the same, and the client needs no change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `inactivity-expulsion`: the "Expulsion instead of a third alert" requirement is removed, and the "Inactivity alert" requirement no longer counts alerts received in the game.

## Impact

- `backend/app/games/match.py`: the expulsion check in `expire_inactivity` and the `alerts_received` counter.
- `backend/tests/games/test_match_inactivity.py` and `backend/tests/games/test_ws_inactivity.py`: tests that assert the alert count or the third-alert expulsion.
- `backend/README.md`: the Inactivity section, which describes the alert count and the expulsion after 2 alerts.
- Frontend: none.
