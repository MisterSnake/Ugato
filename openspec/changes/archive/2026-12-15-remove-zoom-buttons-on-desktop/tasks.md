# Tasks

Every task is a TDD cycle: write the failing test, make it pass with minimal code, then refactor with the suite green.

## 1. Detect a mouse-first device

- [x] 1.1 Red: write a hook test that reports a mouse when `(hover: hover) and (pointer: fine)` matches, touch when it does not or when `matchMedia` is missing, and updates on the query's `change` event. Green: implement the hook. Refactor. Verify with `npm test -- <hook test file>`.

## 2. Hide the buttons for a mouse

- [x] 2.1 Red: in `GameScreen.test.tsx`, assert that with a mouse query mocked the "-", "Fit" and "+" buttons are absent, and that existing button tests still pass with the default (touch). Green: render `.zoom` in `GameBoard` only for touch. Refactor. Verify with `npm test -- src/screens/GameScreen.test.tsx`.
- [x] 2.2 Red: in the how-to-play scene tests, assert a scene shows no zoom buttons with a mouse and keeps "+" on touch. Green: should pass through `GameBoard`; fix any scene-specific code if not. Verify with `npm test -- src/howToPlay`.

## 3. Wheel zoom

- [x] 3.1 Red: test that a `wheel` event up over a cell makes the cells bigger and keeps that cell under the cursor, that it is `preventDefault`ed, and that wheel down at the fit leaves the board fitted. Green: add a non-passive native `wheel` listener on the board area that calls `zoomAt` at the cursor. Refactor. Verify with `npm test -- src/screens/GameScreen.test.tsx`.
- [x] 3.2 Red: test that a wheel with `ctrlKey` (trackpad pinch) zooms the same way and that a large `deltaY` is clamped to a sane step. Green: implement the delta-to-factor conversion. Verify with the same test file.

## 4. Reset with the "0" key

- [x] 4.1 Red: test that after zooming and panning, pressing "0" fits the board, and that it is ignored when typing in an input or with a modifier key. Green: add a `window` key listener, removed on unmount, that sets `custom` to `null`. Refactor. Verify with `npm test -- src/screens/GameScreen.test.tsx`.
- [x] 4.2 Red: test in a scene that the wheel zooms and "0" fits it, and that "A game in action" still starts fitted when revisited. Green: should pass through `GameBoard`. Verify with `npm test -- src/howToPlay`.

## 5. Integration

- [x] 5.1 Run `npm test`, `npm run lint` and `npm run build` in `frontend/` and verify all pass.
- [x] 5.2 Run the dev server and verify in a desktop browser that no zoom buttons show, the wheel zooms around the cursor, "0" fits, and that with touch emulation in devtools the buttons return. Verify that a click still marks a cell after zooming.

## Workflow follow-up

- Archive the change after review, which syncs the delta specs into `game-play` and `how-to-play`.
