# Tasks

## 1. Match: alert on every new turn

- [x] 1.1 Red: in `backend/tests/games/test_match_inactivity.py`, replace `test_a_zero_after_two_alerts_expels_the_player` with a test that drives Ana through two earlier turns where her counter reaches 0 and she answers the alert (then moves), and asserts that a zero on a later turn returns `Alerted("Ana")`. Run `./.venv/Scripts/python.exe -m pytest tests/games/test_match_inactivity.py -q` and verify the new test fails.
- [x] 1.2 Green: in `backend/app/games/match.py`, remove the `alerts_received >= 2` condition from `expire_inactivity`, keeping the second-zero-in-the-same-turn expulsion. Verify the new test passes and `test_a_second_zero_in_the_same_turn_expels_the_player` still passes.
- [x] 1.3 Refactor: remove the now unused `alerts_received` counter from `Match`, and drop the `alerts_received` assertions in `test_a_stale_epoch_is_ignored`, `test_reaching_zero_alerts_the_player` and `test_a_second_zero_in_the_same_turn_expels_the_player` (keep what each test checks through its return values). Verify `grep alerts_received` finds nothing in `backend/` and the file's tests pass.

## 2. WebSocket: a third zero sends an alert

- [x] 2.1 Red: in `backend/tests/games/test_ws_inactivity.py`, replace `test_a_third_zero_in_the_game_expels_the_player` with a test in which Ana's counter reaches 0 on three different turns of hers, she answers each alert with `still_here`, and she receives `inactivity_alert` the third time and stays in the game. Drive the earlier alerts through real turns, not by setting match state. Verify it fails against the code before task 1.2, or, if 1.2 already landed, verify it passes and that it fails when the removed condition is put back temporarily.
- [x] 2.2 Green/Refactor: make any change the test needs, then run the full backend suite with `./.venv/Scripts/python.exe -m pytest -q` and verify it passes.

## 3. Documentation

- [x] 3.1 Update the Inactivity section of `backend/README.md`: the **Alert** bullet no longer says the alert counts as one of the player's alerts, and the **Expulsion** bullet lists only an unanswered alert and a second zero in the same turn. Verify that no mention of "2 alerts" or alert counting remains in the file.
