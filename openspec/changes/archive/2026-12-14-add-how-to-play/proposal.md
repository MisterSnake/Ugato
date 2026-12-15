# Proposal

## Why

New players have nowhere to learn the rules of U Cat: the only description of how a U is formed, scored and chosen, or of how votes, clocks and inactivity work, lives in the specs and in the server. A "How to play" page lets them learn before their first game, on the very screen they will play on.

## What Changes

- Add a "How to play" button to the lobby that opens a new how-to-play view. It works with or without a connection to the server and sends nothing to it.
- The view starts with an index of 7 scenes in two separate sections:
  - **Basics** (needed to play): a game in action, choosing between Us, winning. "A game in action" is a short simulated game that plays by itself, with the other players' turns, and ends with a clear point scored.
  - **More rules**: getting ready, voting to end, clocks, leaving and inactivity.
- Each scene shows the real game components (`GameScreen`, `WinnerScreen`, the preparation overlay, the vote panel, the inactivity alert) fed with a fixed, hand-written game state, with an explanation below and "Previous" / "Next" controls. The page does not copy the game's UI: it renders the same components, so it follows any later change to them.
- Progress is counted per section ("Basics 3 of 6"). After the last Basics scene a checkpoint says the user knows enough to play and offers "More rules" or "Back to lobby". Any scene can also be opened directly from the index.
- Inside a scene, local interactions work as in a game (zoom, pan, "Fit", moving between candidate Us), but actions that would message the server do nothing.
- Countdowns (player clocks, vote, preparation, inactivity alert) run for real; when one reaches zero the scene restarts from its initial state.
- The how-to-play view becomes one of the screens where the client tracks idle time while connected.
- No backend change and no new dependency.

## Capabilities

### New Capabilities
- `how-to-play`: the in-app guide to the rules: its entry from the lobby, the index with its two sections and checkpoint, the scenes built from the real game components, their navigation, their inert actions and their restarting countdowns.

### Modified Capabilities
- `idle-disconnect`: the screens covered by the inactivity period now include the how-to-play view.

## Impact

- Frontend only: `src/App.tsx` (new view, lobby entry, idle screens), `src/screens/HomeScreen.tsx` (new button), new files for the how-to-play view, its scene catalog and its tests, and styles in `src/index.css`.
- The existing game components are reused without changes to their props or behavior.
- No change to the WebSocket protocol, the backend, the training pipeline or the deployment.
