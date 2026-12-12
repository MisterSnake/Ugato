# Proposal

## Why

When a player marks a cell or completes a U, the board changes without drawing the eye. On a board of up to 900 cells it is easy to miss where the last move was or that someone just scored. Short animations in the player's color make every move and every U clear to all players.

## What Changes

- A cell that a player marks plays a 2-second animation in that player's color, seen by every player in the game.
- The 5 cells of a U that a player scores play a more noticeable 3-second animation in that player's color, whose intensity fades over its duration.
- When several Us are possible and the player chooses one, only the chosen U is animated.
- When the marked cell is also part of the U scored, that cell shows only the U animation.
- Animations never change the size of a cell or move the cells around it.
- An animation runs to its end even when other moves arrive meanwhile. It stops early only when the board stops being shown, for example when the game ends and the winner screen replaces it.
- No animation plays for a board as it is first shown (the game start).
- When the user's system asks for reduced motion, the animations show the player's color without pulsing, for the same duration.
- The client finds what to animate by comparing each game state with the previous one. The server and the protocol do not change.

## Capabilities

### New Capabilities
- `cell-animations`: the animations the board plays on cells when a player marks a cell or scores a U.

### Modified Capabilities

None.

## Impact

- Frontend only: `frontend/src/screens/GameBoard.tsx`, a new pure module in `frontend/src/game/` that finds the move and the scored U between two game states, and the cell styles in `frontend/src/index.css`.
- No backend, protocol or deployment changes.
