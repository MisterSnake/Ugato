# Design

## Context

`GameBoard` always renders the `.zoom` group ("-", "Fit", "+"); see proposal.md for motivation. Zoom state lives in `Layout.custom` (`null` means fitted). `viewport.ts` already has `zoomAt(view, factor, anchor, grid, area)`, which keeps the point under `anchor` fixed and clamps between the fit and the largest cell, so the wheel needs no new viewport logic. A mouse left click marks directly and a drag pans. "How to play" scenes reuse `GameBoard`, and `.how-to-play-stage.bare .zoom` is already hidden by CSS.

## Goals / Non-Goals

**Goals:**
- Remove the three buttons for a mouse-first device without losing any zoom capability there.
- Keep touch behavior exactly as it is.

**Non-Goals:**
- Keyboard zoom shortcuts other than "0".
- Double-click to reset (see Decisions).
- Changing zoom limits, pinch or pan.

## Decisions

**Detecting desktop with `(hover: hover) and (pointer: fine)`.** A small hook around `matchMedia`, subscribed to its `change` event, so the buttons follow the input device and not the window width. Alternatives: viewport width (wrong: a narrow desktop window still has a mouse, a landscape tablet does not), and last `pointerType` seen (accurate but makes the buttons appear mid-session). Known limit: a touch laptop reports a mouse, so it gets wheel and "0" but no buttons; its touchscreen still pinches.

The buttons are not rendered (rather than hidden with CSS) when the query matches, so they leave the accessibility tree and tests can assert their absence. Where `matchMedia` is missing (jsdom), the hook defaults to touch, so existing button tests keep working and tests for the mouse mock `matchMedia`.

**Wheel zoom through `zoomAt`.** A native `wheel` listener on the board area, added with `{ passive: false }` so it can call `preventDefault` (React's `onWheel` is passive and cannot). The factor is derived from `deltaY` (for example `ZOOM_STEP ** (-deltaY / 100)`, clamped per event so trackpads and wheels with large deltas both feel sane), anchored at the cursor relative to the area, as `pointOf` does. Zooming out at the fit is a no-op because `zoomAt` clamps; the board stays fitted.

**Reset with the "0" key, not double-click.** A mouse left click marks a cell immediately, so a double-click would mark on its first click before it could mean "reset". Making it safe needs timing arbitration between marking and resetting, which the tap detector does not have. A key needs none. The key listener is on `window` while the board is mounted, and it ignores events from inputs, textareas and with modifier keys. It sets `custom` to `null`, like "Fit".

**Applies to scenes unchanged.** Because scenes use `GameBoard`, they get the same behavior with no scene-specific code.

## Risks / Trade-offs

- [The "0" shortcut is undiscoverable] → Acceptable for now. The wheel can always zoom back out to the fit, so the key is only a convenience. A hint in "How to play" can come later.
- [Trackpad pinch on desktop arrives as `wheel` with `ctrlKey`] → It zooms through the same handler, and `preventDefault` stops browser zoom over the board.
- [A hybrid device switching input mode while the page is open] → The `change` listener on the media query re-renders the buttons.
- [Wheel events count as activity for idle-disconnect] → Intended by that spec; no change.
