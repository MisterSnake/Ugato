# Design

## Context

See proposal.md for the motivation and specs/cell-animations/spec.md for the required behavior.

- The server sends the whole board in every `game_state`: each cell is `null` or `{ owner, disabled }`, plus `lastMove`. No message says which U was just scored.
- `GameBoard` renders up to 900 cells through the memoized `Cells` component, so panning and zooming do not re-render them. Cells are 32px boxes in a CSS grid with a transparent border, and the whole board is scaled with one `transform`.
- Each colored cell already has a `color-<name>` class that sets `--player` to its owner's color. The cell's `::after` draws the last-move dot, and `.selected` / `.candidate` / `.dimmed` style the cell box itself.
- `game_over` replaces the playing screen with `WinnerScreen` at once, which unmounts `GameBoard`.

## Goals / Non-Goals

**Goals:**
- Find the marked cell and the scored U from two consecutive game states, in a pure, unit-tested function.
- Keep each animation independent of later game states, so it neither restarts nor stops early.
- Keep the 900-cell board cheap: animate only a few cells, with properties that do not trigger layout.

**Non-Goals:**
- Any backend or protocol change.
- Delaying the winner screen so the last animation can finish.
- Animating the local touch selection, the candidate Us or players leaving.
- Sound.

## Decisions

### 1. Detect moves on the client by diffing game states

A new pure module in `frontend/src/game/` (for example `boardChanges.ts`) takes the previous and the next `Board` and returns:
- `marked`: the cell that went from `null` to owned, if any.
- `scored`: the cells that went from `disabled: false` to `disabled: true`, if any.

The animation color is the color of each cell's owner, which the cell already carries through `color-<name>`. A mark is always owned by the player who made it, and a U is always made of the scorer's cells, so no extra color plumbing is needed.

This covers every case in the spec without special code: a single U scored with the mark gives both `marked` and `scored` in one diff; in the `choose` phase the mark arrives first and only the chosen U's cells become disabled later; a player who leaves while choosing disables nothing.

*Alternatives:* using only `lastMove` to find the mark (equivalent, but diffing the board keeps both detections in one function); a new server message naming the scored U (cleaner contract, but changes backend and protocol for something the client can already derive).

### 2. GameBoard owns the active animations, cleared by timers

`GameBoard` keeps the previous board it was rendered with and a map from cell key (`row-col`) to the active animation kind (`mark` or `u`). When a new board arrives, it diffs it against the previous one, adjusting state during render, the same pattern the component already uses for `revealKey`. No diff runs for the first board it renders, so `game_started` animates nothing.

- A `marked` cell gets `mark`, unless it is also in `scored`.
- Each `scored` cell gets `u`, replacing any `mark` on it.
- Each started animation schedules a timeout (2000 ms or 3000 ms) that removes its entry only if the entry is still the same animation. A `mark` replaced by a `u` must not remove the `u` when the `mark`'s timeout fires.
- The effect cleanup clears all timeouts, so unmounting (game over, leaving) stops everything at once.

Timers rather than `animationend` decide when an animation ends. That way the duration does not depend on CSS running, which matters in jsdom tests and with reduced motion, where there is no keyframe animation to end.

A cell keeps the same animation class from start to end. A CSS animation does not restart when other classes on the element change (`last-move`, `dimmed`, a new `game_state`). It only restarts when its animation is removed and applied again, which happens only for the intended `mark` → `u` swap. At most one animation per cell can be active, because a cell is marked once and disabled once.

*Alternatives:* deriving animations from `lastMove` on each render (restarts or stops when the next move arrives, which breaks "run to their end"); keeping the state in `App.tsx` (spreads a board-only concern into the screen state machine).

### 3. Draw the animation on `::before`, without touching the cell box

The `Cells` component adds `anim-mark` or `anim-u` to the animated cells. The CSS draws on the cell's `::before`: `position: absolute; inset: 0; border-radius: inherit; pointer-events: none`, animating only `opacity` and `box-shadow` (inset glow, and an outer glow for the U), in `var(--player)`.

- No `transform`, `width`, `height`, `border` or `margin` change on `.cell`, so the grid never reflows. An outer glow paints over the neighbors without moving them, and `z-index` on the animated cell keeps it above them.
- `::after` stays free for the last-move dot, so the marked cell keeps showing it.
- `.selected` / `.candidate` keep styling the cell box, so they do not fight with the animation.
- `.dimmed` filters the whole cell, `::before` included, so the mark animation shows dimmed under the choice overlay, as decided.
- Sizes use `--hairline`, like the existing styles, so the glow looks the same at any zoom.

Keyframes:
- `cell-mark` (2s): one soft inset glow that rises fast and fades out.
- `cell-u` (3s): three pulses of an inset fill and an outer glow, with peaks around opacity 1 → 0.6 → 0.25, in a single keyframes rule.

Under `prefers-reduced-motion: reduce`, both classes set `animation: none` and show a steady inset highlight in `var(--player)`. The timers still remove it after 2s or 3s.

*Alternatives:* `transform: scale()` on the cell (does not reflow, but visually covers the neighbors and fights the board's own scaling); an overlay layer positioned over the board (more code to track cell positions through pan, zoom and rotation, for no visible gain).

### 4. Rendering cost

`Cells` gets the animation map as a new prop. It changes only when an animation starts or ends, a few times per move, and `game_state` already re-renders `Cells` on every move. Panning and zooming still do not re-render it.

## Risks / Trade-offs

- [The animation in the winning move is never seen, because `game_over` unmounts the board at once] → Accepted on purpose: the requirement stops animations when the board closes.
- [Rotating the device mid-animation reorders the cells in the DOM, and some browsers may restart a moved element's animation] → Rare and harmless. The timer still ends it on time.
- [The glow of an animated cell is hidden under a neighbor painted later] → `z-index: 1` on animated cells, as `.selected` already does.
- [The CSS cannot be checked in jsdom] → Tests cover the classes and the timing. The size invariant and the look are checked by hand in the browser, at several zoom levels and in portrait.
- [Many outer glows at once cost paint time on large boards] → At most 5 cells glow per U, plus one per mark, for at most 3 seconds.
