# Spec Delta

## MODIFIED Requirements

### Requirement: Board fits the screen and zooms
The board SHALL start fitted to the space available. The user SHALL zoom it with a pinch and pan it with one finger or by dragging. With a mouse as the primary input, the wheel SHALL zoom around the cursor, "0" SHALL return to the fit, and the "-", "Fit" and "+" buttons SHALL NOT be shown; otherwise they SHALL be. Only the board SHALL zoom. A touch SHALL count as a tap only if it moved little and used one finger. Zoom and pan SHALL reset on rotation.

#### Scenario: Zoom buttons
- **GIVEN** the board is fitted on a device whose primary input is a touch screen
- **WHEN** the user presses "+"
- **THEN** the cells get bigger and the turn bar keeps its size

#### Scenario: No buttons with a mouse
- **GIVEN** the user's primary input is a mouse
- **WHEN** the game screen is shown
- **THEN** the "-", "Fit" and "+" buttons are not shown

#### Scenario: Wheel zooms around the cursor
- **GIVEN** the board is fitted and the user's primary input is a mouse
- **WHEN** the user turns the wheel up with the cursor over a cell
- **THEN** the cells get bigger, that cell stays under the cursor and the page does not scroll

#### Scenario: Wheel stops at the fit
- **GIVEN** the board is fitted and the user's primary input is a mouse
- **WHEN** the user turns the wheel down
- **THEN** the board stays fitted

#### Scenario: Returning to the fit
- **GIVEN** the user zoomed and panned the board with the wheel and a drag
- **WHEN** the user presses the "0" key
- **THEN** the board is fitted again

#### Scenario: Pan does not mark
- **GIVEN** it is the user's turn
- **WHEN** the user drags a finger across the board
- **THEN** the board pans and no cell is selected
