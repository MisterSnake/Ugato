# Proposal

## Why

The "-", "Fit" and "+" buttons under the board take space and add clutter on desktop, where the user has a mouse and a large screen. They exist because the mouse has no other way to zoom. A mouse wheel is the natural control there, so the buttons can go once it is supported.

## What Changes

- On a device whose primary input is a mouse (`(hover: hover) and (pointer: fine)`), the board no longer shows the "-", "Fit" and "+" buttons. Touch devices keep them.
- The mouse wheel zooms the board around the cursor, within the same limits as the buttons (from the fit up to the largest cell size). The page does not scroll or browser-zoom while the wheel is over the board.
- Pressing the `0` key returns the board to the fit, replacing "Fit" on desktop.
- Pinch zoom, drag to pan and the zoom reset on rotation are unchanged.
- Scenes of "How to play" follow the same rule, since they reuse the game board.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `game-play`: the requirement "Board fits the screen and zooms" now depends on the input device: buttons for touch, wheel and `0` key for mouse.
- `how-to-play`: the requirement on interactions inside a scene mentions "Fit" and zoom, and must cover the wheel and the `0` key too.

## Impact

- `frontend/src/screens/GameBoard.tsx`: hide the zoom buttons for a mouse, add the wheel and key handlers.
- `frontend/src/game/viewport.ts`: no new logic expected; `zoomAt` already exists and is tested.
- `frontend/src/index.css`: the `.zoom` group is hidden by a media query or not rendered.
- `frontend/src/screens/GameScreen.test.tsx` and the how-to-play scene tests: update the button assertions and add wheel and key tests.
- No backend, API or dependency changes.
