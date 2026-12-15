# how-to-play Specification

## Purpose

Teaches the rules of the game inside the app, before or between games, through scenes that show the real game screen in typical situations with a short explanation of each.

## Requirements

### Requirement: How to play button in the lobby
The lobby SHALL show a "How to play" button below the game buttons, smaller and less prominent than "Create game". It SHALL be enabled whatever the state of the connection, including while connecting and while disconnected. Pressing it SHALL open the how-to-play index without sending anything to the server.

#### Scenario: Opens the index
- **GIVEN** the lobby is connected
- **WHEN** the user clicks "How to play"
- **THEN** the how-to-play index opens and no message is sent to the server

#### Scenario: Available while disconnected
- **GIVEN** the lobby shows "Can't reach the server."
- **WHEN** the user looks at the lobby
- **THEN** "How to play" is enabled while "Create game" is disabled

### Requirement: Scenes in two sections
The guide SHALL have 7 scenes in two sections, in this order. "Basics", what is needed to play: "A game in action", "Choosing between Us", "Winning". "More rules": "Getting ready", "Voting to end", "Clocks", "Leaving and inactivity". The text of every scene SHALL be short: one or two sentences.

#### Scenario: Section contents
- **WHEN** the user opens the how-to-play index
- **THEN** the "Basics" section lists its 3 scenes and the "More rules" section lists its 4 scenes, in the order above

### Requirement: How-to-play index
The index SHALL show the "Basics" and "More rules" sections as separate groups, each with its scene titles, a "Start" button that opens the first Basics scene and a "Back to lobby" button. Choosing a scene title SHALL open that scene directly.

#### Scenario: Start
- **GIVEN** the how-to-play index is open
- **WHEN** the user clicks "Start"
- **THEN** the scene "A game in action" opens

#### Scenario: Open a scene directly
- **GIVEN** the how-to-play index is open
- **WHEN** the user chooses "Voting to end"
- **THEN** the scene "Voting to end" opens

#### Scenario: Back to lobby from the index
- **GIVEN** the how-to-play index is open
- **WHEN** the user clicks "Back to lobby"
- **THEN** the lobby is shown

### Requirement: Scene layout
Each scene SHALL show the game screen in the scene's situation, and below it the scene title, its position within its own section ("Basics 2 of 3", "More rules 2 of 4"), its explanation, and "Index", "Previous" and "Next" buttons. The explanation and buttons SHALL stay visible and usable whatever the scene shows.

#### Scenario: Position within the section
- **WHEN** the scene "Choosing between Us" is open
- **THEN** it shows "Basics 2 of 3"

#### Scenario: Position in the second section
- **WHEN** the scene "Voting to end" is open
- **THEN** it shows "More rules 2 of 4"

#### Scenario: Back to the index
- **GIVEN** a scene is open
- **WHEN** the user clicks "Index"
- **THEN** the how-to-play index is shown

### Requirement: Moving between scenes
"Next" SHALL open the next scene of the same section and "Previous" the one before it. "Previous" on the first scene of a section SHALL open the index. "Next" on the last Basics scene SHALL open the checkpoint. On the last More rules scene, "Next" SHALL be replaced by "Back to lobby".

#### Scenario: Next within a section
- **GIVEN** the scene "A game in action" is open
- **WHEN** the user clicks "Next"
- **THEN** the scene "Choosing between Us" opens

#### Scenario: Previous from the first scene of a section
- **GIVEN** the scene "Getting ready" is open
- **WHEN** the user clicks "Previous"
- **THEN** the how-to-play index is shown

#### Scenario: End of the guide
- **GIVEN** the scene "Leaving and inactivity" is open
- **WHEN** the user clicks "Back to lobby"
- **THEN** the lobby is shown

### Requirement: Checkpoint after the basics
After the last Basics scene, the guide SHALL show a checkpoint saying "You know enough to play!", with a "More rules" button that opens the first More rules scene, a "Back to lobby" button and a "Previous" button that opens the last Basics scene. Basics SHALL never lead into More rules without passing through the checkpoint.

#### Scenario: Reaching the checkpoint
- **GIVEN** the scene "Winning" is open
- **WHEN** the user clicks "Next"
- **THEN** the checkpoint shows "You know enough to play!" with "More rules" and "Back to lobby"

#### Scenario: Continue to more rules
- **GIVEN** the checkpoint is shown
- **WHEN** the user clicks "More rules"
- **THEN** the scene "Getting ready" opens

#### Scenario: Stop after the basics
- **GIVEN** the checkpoint is shown
- **WHEN** the user clicks "Back to lobby"
- **THEN** the lobby is shown

### Requirement: Scenes show the real game interface
A scene SHALL show the same game screen, winner screen, overlays, panels, notices and alerts as a real game, with the same appearance and behavior for the same game state, so the guide follows any change to them. Overlays and alerts a scene shows SHALL cover only the game screen, not the explanation or the buttons of the scene.

#### Scenario: Same screen as in a game
- **GIVEN** a game state shown in a real game
- **WHEN** a scene shows the same game state
- **THEN** the turn bar, board, player list and buttons look the same as in the game

#### Scenario: Alert stays within the scene
- **WHEN** the scene "Leaving and inactivity" shows the inactivity alert
- **THEN** the scene's "Index", "Previous" and "Next" buttons can still be used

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

### Requirement: Countdowns run and restart the scene
The countdowns a scene shows (player clocks, the vote, the preparation and the inactivity alert) SHALL count down as in a game. When any of them reaches zero, the scene SHALL restart from its initial state, so no countdown is left showing zero. Opening a scene SHALL always start it from its initial state.

#### Scenario: Clock runs
- **GIVEN** the scene "Clocks" is open
- **WHEN** a few seconds pass
- **THEN** the user's clock shows less time than when the scene opened

#### Scenario: Restart at zero
- **GIVEN** the scene "Voting to end" is open
- **WHEN** the vote's countdown reaches zero
- **THEN** the scene restarts with its vote countdown back at its initial value

#### Scenario: Fresh scene on return
- **GIVEN** the user zoomed the board in the scene "A game in action" and moved to the next scene
- **WHEN** the user returns to "A game in action"
- **THEN** it shows its initial state with the board fitted

### Requirement: Simulated game
The scene "A game in action" SHALL play a whole game by itself, with no input from the user and without the server: the user and two other players, "Ana" and "Luis", take turns marking cells on the real game screen, so the user sees the other players' turns pass. A short caption of a few words SHALL say what each step is. The user SHALL form a U first, and the game SHALL then go on for several more turns until Luis, the green player, forms a U that opens in another direction than the user's. The scene SHALL then play again from the start.

#### Scenario: Starts on the user's turn
- **WHEN** the scene "A game in action" opens
- **THEN** the board is empty, the caption says "Your turn: mark a cell" and the turn bar shows "Your turn!"

#### Scenario: Other players play
- **GIVEN** the scene is playing and the user has just marked a cell
- **WHEN** the next steps pass
- **THEN** the turn bar shows "Ana's turn" and then "Luis's turn", each marks a cell, and it is the user's turn again

#### Scenario: Plays again
- **GIVEN** the simulated game has ended
- **WHEN** its last step has been shown
- **THEN** the scene starts again from its first step

### Requirement: Point scored shown clearly
Every time the simulated game scores, for the user or for Luis, the scene SHALL show the U's cells disabled with the U animation, a large "+1" with "<name> scored!" over the game, and that player's score raised by 1 and highlighted.

#### Scenario: A point is scored
- **WHEN** the simulated game reaches the user's U
- **THEN** the U's 5 cells show the hatch of disabled cells with the U animation, "+1" and "You scored!" show over the game, and the user's score in the player list is 1

### Requirement: Basics scenes
The other Basics scenes SHALL show: the choose phase with 2 candidate Us, where "Confirm" scores the U that is shown, as in a game, with the same clear display of the point as the simulated game and then offers the choice again after a few seconds, without sending anything to the server; and the winner screen of a full board the user won.

#### Scenario: Choosing between Us
- **WHEN** the scene "Choosing between Us" is open
- **THEN** the turn bar shows "Choose your U (1 of 2)" with "Previous", "Next" and "Confirm", and the first candidate is highlighted with the other cells dimmed

#### Scenario: Winning
- **WHEN** the scene "Winning" is open
- **THEN** the winner screen shows "You win!" and every player's final score

### Requirement: More rules scenes
The More rules scenes SHALL show: the preparation overlay at the start of a game, with its countdown and "I am ready"; an open vote proposed by another player that the user has not voted in; a timed game with every player's clock, the user's running, and a notice that another player ran out of time; and a game where one player left, with their cells faded and "(left)" in the player list, a notice that a player was removed for inactivity and the inactivity alert.

#### Scenario: Getting ready
- **WHEN** the scene "Getting ready" is open
- **THEN** the preparation overlay shows its countdown, who plays first and "I am ready", and "Leave game" is disabled

#### Scenario: Voting to end
- **WHEN** the scene "Voting to end" is open
- **THEN** the voting panel shows that another player wants to end the game, the seconds left, and "End game" and "Keep playing"

#### Scenario: Clocks
- **WHEN** the scene "Clocks" is open
- **THEN** every player shows a clock, the user's is running, and a notice says another player ran out of time

#### Scenario: Leaving and inactivity
- **WHEN** the scene "Leaving and inactivity" is open
- **THEN** a player is marked "(left)" with faded cells, a notice says a player was removed for inactivity, and the inactivity alert is shown over the game screen

### Requirement: Guide independent of the connection
The guide SHALL work the same with or without a connection to the server and SHALL send nothing to it. Opening or using the guide SHALL neither open nor close the connection, and the lobby SHALL keep receiving its updates meanwhile. Returning to the lobby SHALL show its current state. All text of the guide SHALL be in English.

#### Scenario: Guide while disconnected
- **GIVEN** the lobby is disconnected
- **WHEN** the user opens "How to play" and moves through every scene
- **THEN** every scene shows normally and no connection is opened

#### Scenario: Lobby updated meanwhile
- **GIVEN** the user is in the guide with a live connection
- **WHEN** another user creates a game and the user returns to the lobby
- **THEN** the lobby lists that game
