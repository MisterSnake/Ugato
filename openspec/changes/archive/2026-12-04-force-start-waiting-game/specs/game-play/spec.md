# Spec Delta

## MODIFIED Requirements

### Requirement: Game starts when it fills up
The system SHALL start a game the moment its player count reaches `maxPlayers`, or when its host starts it early as `waiting-timeout` describes, in which case `maxPlayers` SHALL first be set to the number of players. It SHALL shuffle the players into a random turn order, create an empty board of `boardWidth` x `boardHeight` cells, and send `game_started` with the full game state to every player in the game, after the usual `game_joined` and `game_updated` messages.

#### Scenario: Last seat starts the game
- **GIVEN** "Partida 1" has maxPlayers 2 and 1 player, "Esteban"
- **WHEN** "Ana" joins "Partida 1"
- **THEN** Ana receives `game_joined` then `game_started`, Esteban receives `game_updated` then `game_started`, and both states show an empty 12 x 10 board

#### Scenario: Game with room does not start
- **GIVEN** "Partida 1" has maxPlayers 3 and 1 player
- **WHEN** a second player joins
- **THEN** no `game_started` is sent

#### Scenario: Early start
- **GIVEN** "Partida 1" has maxPlayers 4, players "Esteban" (host) and "Ana", and a wait alert has been sent to Esteban
- **WHEN** Esteban sends `start_game`
- **THEN** Esteban and Ana receive `game_started` with a turn order of exactly those two players, and the game's summary shows maxPlayers 2
