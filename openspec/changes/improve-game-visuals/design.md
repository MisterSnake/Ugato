# Design

## Context

See proposal.md for the motivation. The current state:

- `GameScreen.tsx` renders each player-list entry as one text node, `${name} ${score}`, followed by `<PlayerClock>`. Tests read the entries through `textContent` (`listedScores()` returns strings such as `"Ana 0 1:15"`).
- `.clock` already sets `font-variant-numeric: tabular-nums`, but only the player clocks and the choose clock use it. That doesn't stop the shifting: `formatClock` switches from `m:ss` (4 characters) to `s.t` (3), and `.scores .clock.running` sets `font-weight: 600`, which makes the clock wider.
- The vote, preparation, wait, idle and inactivity countdowns put the number straight into a sentence ("Closing in 9 s"), with no element or class of their own. The preparation countdown uses Lilita One, the display font, which may have no tabular digits.
- `icons.tsx` has decorative `aria-hidden` SVG icons sized in `em` and filled with `currentColor`, and already includes `ClockIcon`. `index.css` has a `.visually-hidden` class and `.color-<name>` classes that set `--player`.
- Tests run on jsdom, which does no layout, so they can't measure widths.
- Every countdown is shorter than 100 seconds (the vote lasts 30 s, the alerts and the preparation are short), except the player clocks, which start at 60 s or less and gain an increment each turn.

## Goals / Non-Goals

**Goals:**
- One shared way to lay out a countdown number, used by all seven countdowns.
- A player-list entry made of separate name, score and clock elements, each with a meaning screen readers can announce.

**Non-Goals:**
- Changing the countdown formats (`m:ss` / `s.t`, `N s`), the countdown logic (`useCountdown`, `voteCountdown`) or any message.
- Shortening names anywhere except the game screen's player list.
- Restyling the rest of the game screen.

## Decisions

### 1. A shared `.countdown` box sized in `em`, not `ch`

Each countdown number goes in an element with the class `countdown`: `display: inline-block`, `text-align: end`, `font-variant-numeric: tabular-nums`, and a `min-width` that fits the widest value it shows. A modifier sets the size:

- `countdown clock-time` for the player clocks and the choose clock: wide enough for `0:00` in bold.
- `countdown seconds` for the alerts, the vote and the preparation: wide enough for two digits.

The width is set in `em` because `ch` follows the font weight: a running clock is bold, so a width in `ch` would grow when the clock starts and shift its neighbours anyway. The `em` values are tuned in the browser for the bold weight, so the regular weight fits inside them.

`min-width` rather than `width`: a player clock above `9:59` is rare, and it can grow rather than get cut off.

Alternatives considered:
- `tabular-nums` alone: doesn't handle the change in length, or the punctuation.
- Dropping the bold on a running clock, so `ch` works: it changes a look the turn-timer spec's screen already relies on. Kept as a fallback if `em` tuning proves fragile.
- Padding the text, for example `" 9.9"`: depends on how wide a space is and changes the text tests and screen readers see.

A small `Countdown` component (`<span className="countdown ...">`) wraps the number, so the seven call sites use it the same way. `PlayerClock` and `TurnText` keep their `clock`/`running` classes on the same element.

### 2. The player-list entry is split into name, score and clock

Each `<li>` holds, in order:

1. the swatch, as now
2. `<span className="player-name" title={fullName}>{shortName(name)}</span>`
3. `<span className="score"><StarIcon /><span className="visually-hidden">score </span>{score}</span>`
4. " (left)", when it applies
5. `<span className="player-clock"><ClockIcon /><span className="visually-hidden">time </span><PlayerClock/></span>`, in a timed game

The score is bold and colored with the entry's `--player`, and the star has the same color. The clock icon has the clock's own color, which is muted, or bright while the clock runs. The hidden words make a screen reader say "Esteban score 3 time 0:30". The icons stay decorative, as `icons.tsx` already does.

Alternative considered: an `aria-label` on the `<li>`. It would hide the visible text from tests that query by text, and it repeats content that already exists.

### 3. `shortName` is a pure helper in `src/game/`

`shortName(name: string): string` returns the name unchanged when it has 10 characters or fewer. Otherwise it returns the first 9 characters plus `…` (U+2026). It counts code points with `Array.from`, so an emoji isn't split in half. It sits next to the other pure helpers in `src/game/`, with its own unit test, and only `GameScreen` uses it. The full name goes in the `title` attribute, and only when the name was shortened.

Alternative considered: CSS `text-overflow: ellipsis` with a `max-width`. It cuts by pixel width, not by character count as the spec requires, and it can't be tested in jsdom.

### 4. Tests check structure; a manual check covers the layout

jsdom can't measure widths, so the fixed width is tested through its contract: each countdown is rendered inside an element with the class `countdown` (and the right modifier), and its text is unchanged. The real width behaviour is checked by hand in the browser, at the 10-second crossing and the turn change. Existing tests that read whole `textContent` strings (`"Ana 0 1:15"`) are rewritten to read the name, score and clock elements, or to use the new accessible text ("Ana score 0 time 1:15").

## Risks / Trade-offs

- [`@fontsource/poppins` may not ship the `tnum` feature] → The fixed box still stops the neighbours from moving, and digits could only move inside the box. Check during implementation, and accept it if missing.
- [Lilita One, used by the preparation countdown, likely has no tabular digits] → The `countdown seconds` box is sized for its widest two digits in that font.
- [`em` widths are tuned by eye and may be slightly off on another platform's fallback font] → Leave a small margin in each `min-width`.
- [A player clock above `9:59` is wider than its box] → `min-width` lets it grow. This only happens after many increments in a slow game, and the shift then happens once rather than every tick.
- [Shortened names in the player list next to full names in the turn bar] → Accepted, by decision. The tooltip gives the full name.
