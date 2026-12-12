# Tasks

Every task follows Red-Green-Refactor: (1) write the failing test and run `npm test` from `frontend/` to see it fail, (2) write the minimal code that makes it pass, (3) refactor with the suite green.

## 1. Detect board changes (`frontend/src/game/boardChanges.ts`)

- [x] 1.1 Marked cell: (1) write failing tests in `boardChanges.test.ts` that a cell going from `null` to owned is returned as `marked`, and that identical boards give no `marked`; (2) implement the pure diff function; (3) refactor. Verify: `npm test -- src/game/boardChanges.test.ts` passes.
- [x] 1.2 Scored U: (1) write failing tests that the cells going from `disabled: false` to `disabled: true` are returned as `scored`, both in the same diff as the mark (one U scored at once) and in a later diff without a mark (U chosen in the `choose` phase), and that a player leaving gives no `scored`; (2) extend the function; (3) refactor. Verify: `npm test -- src/game/boardChanges.test.ts` passes.

## 2. Track active animations in `GameBoard`

- [x] 2.1 Mark animation class and duration: (1) write a failing component test (fake timers, a rendered `GameBoard` given a first state, then a state with a new mark) that the marked cell gets `anim-mark`, no other cell has an animation class, and the class is gone after 2000 ms but present at 1999 ms; (2) keep the previous board and an animation map in `GameBoard`, diff during render, pass the map to `Cells`, and schedule the removal timeout; (3) refactor. Verify: the new test passes.
- [x] 2.2 No animation on the first board: (1) write a failing test that rendering a first state with a `lastMove` and disabled cells gives no cell an animation class; (2) skip the diff when there is no previous board; (3) refactor. Verify: the test passes.
- [x] 2.3 U animation: (1) write a failing test that, after a state that disables 5 cells, those 5 cells get `anim-u` for 3000 ms and then lose it; (2) add the `u` kind and its 3000 ms timeout; (3) refactor. Verify: the test passes.
- [x] 2.4 U replaces mark: (1) write failing tests that a mark that scores a U at once leaves the marked cell with `anim-u` and without `anim-mark`, and that in the `choose` flow a cell whose `anim-mark` is still active switches to `anim-u` when the chosen U includes it and keeps `anim-u` past the old mark's 2000 ms timeout; (2) apply the replacement rule and make the timeouts remove only their own animation; (3) refactor. Verify: the tests pass.
- [x] 2.5 Only the chosen U: (1) write a failing test that, with two candidate Us, no cell gets `anim-u` while the state is in `choose`, and after the choice only the chosen candidate's cells get it; (2) fix anything the test exposes (the diff should already cover it); (3) refactor. Verify: the test passes.
- [x] 2.6 Animations run to their end: (1) write a failing test that a U animation started 1000 ms earlier keeps `anim-u` when a new state with another mark arrives, and still ends at 3000 ms from its own start, while the new mark gets its own `anim-mark`; (2) make sure new states only add or replace entries and never clear unrelated ones; (3) refactor. Verify: the test passes.
- [x] 2.7 Stop when the board closes: (1) write a failing test that unmounting `GameBoard` during an animation leaves no pending timers (`vi.getTimerCount()` is 0) and no warnings; (2) clear all timeouts in the effect cleanup; (3) refactor. Verify: the test passes, and `npm test -- src/App.test.tsx` still passes for `game_over` going straight to the winner screen.

## 3. Animation styles (`frontend/src/index.css`)

- [x] 3.1 Mark and U keyframes: (1) write a failing test that an animated cell keeps its `color-<owner>` class, gets `anim-mark` or `anim-u`, and keeps `last-move` on the marked cell, so `--player` and the last-move dot apply to it; (2) add the `::before` layer for `.cell.anim-mark` and `.cell.anim-u` (`inset: 0`, `border-radius: inherit`, `pointer-events: none`, `z-index` on the cell), the 2s `cell-mark` keyframes and the 3s `cell-u` keyframes with three fading pulses, animating only `opacity` and `box-shadow` with sizes in `--hairline`; (3) refactor. Verify: the test passes, and `npm run build` and `npm run lint` succeed.
- [x] 3.2 Reduced motion: add a `prefers-reduced-motion: reduce` block that sets `animation: none` on both layers and shows a steady inset highlight in `var(--player)`. CSS media queries cannot be tested in jsdom, so verify by hand: with reduced motion emulated in the browser dev tools, a mark and a U show a steady highlight that disappears after 2s and 3s.

## 4. Integration check in the browser

- [x] 4.1 With the backend and `npm run dev` running and two browser windows in one game, verify by hand: both players see the 2s mark animation and the 3s fading U animation in the mover's color; with two candidate Us only the chosen one animates; no cell changes size or moves at minimum zoom, maximum zoom and in portrait; a mark during a U animation does not restart it; the winner screen appears at once after the last move.
- [x] 4.2 Run the full suite and build from `frontend/` (`npm test`, `npm run lint`, `npm run build`) and verify they all pass.

## Workflow follow-up

- Archive the change with the `openspec-archive-change` workflow once it is implemented and reviewed.
