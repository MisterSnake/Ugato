# Proposal

## Why

On the game screen, each player's score and clock are two bare numbers side by side ("Esteban 0 0:10"), so they are easy to mix up. Every countdown in the app also changes width as it ticks (for example "0:10" to "9.9", "10 s" to "9 s", or a clock turning bold when it starts), which shifts the elements around it so they appear to wobble. Long player names, up to 20 characters, also make the player list wide.

## What Changes

- The player list on the game screen shows each score as its own element, marked with a star icon and in bold, and each clock marked with a clock icon, so a score cannot be mistaken for a time. Screen readers hear them labelled as score and time.
- Every countdown shown on screen takes a fixed width that does not change as its value changes, so nothing around it moves. This covers the player clocks, the choose clock, the vote countdown, the preparation countdown, the wait alert, the idle-disconnect alert and the inactivity alert.
- In the game screen's player list, a name longer than 10 characters is shown as its first 9 characters followed by "…" (10 characters in all). The full name stays available as a tooltip. This is display only: names are still accepted up to 20 characters, and every other place that shows a name shows it in full.
- Frontend only. No message, server or validation change.

## Capabilities

### New Capabilities
- `countdown-display`: how countdowns are laid out on screen, so a ticking value never moves the elements around it.

### Modified Capabilities
- `game-play`: the "Game screen" scenario no longer reads the player list as plain "Ana 0" text; new requirements mark the score in the player list as a distinct, starred element and shorten long names there to 10 characters.
- `turn-timer`: a new requirement marks each player's clock with a clock icon, so it is told apart from the score.

## Impact

- Frontend: `src/screens/GameScreen.tsx`, `PlayerClock.tsx`, `TurnText.tsx`, `VotePanel.tsx`, `PreparationOverlay.tsx`, `WaitAlert.tsx`, `IdleAlert.tsx`, `InactivityAlert.tsx`, `icons.tsx` (new star icon), `src/index.css`, a new name-shortening helper, and their tests. Tests that look for the player list text "Ana 0" will change.
- Backend, WebSocket messages, `validation.ts` / `validation.py`: no change.
