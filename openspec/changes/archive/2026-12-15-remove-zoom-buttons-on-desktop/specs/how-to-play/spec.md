# Spec Delta

## MODIFIED Requirements

### Requirement: Local interactions work, server actions do nothing
Inside a scene, interactions that a game handles on the device SHALL work as in a game: zooming (with a pinch, the zoom buttons on touch devices, or the wheel on a device with a mouse), panning, returning to the fit ("Fit" on touch devices, the "0" key with a mouse), selecting a cell with a touch and moving between candidate Us. Actions that a game would send to the server ("Mark", a mouse click on a cell, "Propose ending", "End game", "Keep playing", "I am ready", "I'm here", "Leave game" and "Close") SHALL send nothing, change neither the board nor the scores and SHALL NOT leave the scene.

#### Scenario: Zoom in a scene
- **GIVEN** a scene with the board is open on a touch device
- **WHEN** the user clicks "+"
- **THEN** the board zooms in

#### Scenario: Wheel zoom in a scene
- **GIVEN** a scene with the board is open and the user's primary input is a mouse
- **WHEN** the user turns the wheel up over the board
- **THEN** the board zooms in and no zoom buttons are shown

#### Scenario: Moving between candidate Us
- **GIVEN** the scene "Choosing between Us" shows "Choose your U (1 of 2)"
- **WHEN** the user clicks "Next" in the turn bar
- **THEN** the turn bar shows "Choose your U (2 of 2)" and the second candidate is highlighted

#### Scenario: A mark changes nothing
- **GIVEN** the scene "A game in action" is open
- **WHEN** the user clicks an empty cell with a mouse
- **THEN** the cell stays empty, nothing is sent to the server and the scene stays open

#### Scenario: Leave game in a scene
- **GIVEN** a scene shows the "Leave game" button enabled
- **WHEN** the user clicks it
- **THEN** the scene stays open and nothing is sent to the server
