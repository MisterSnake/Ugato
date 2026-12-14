# Spec Delta

## MODIFIED Requirements

### Requirement: End-vote attempts
Each player who is not an AI player SHALL start the game with 2 attempts to propose ending it; AI players SHALL have 0. Proposing SHALL need at least 1 attempt. When a vote fails, its proposer SHALL lose 1 attempt and every other player still in the game who is not an AI player SHALL gain 1, never going above 2. A vote that ends the game or is cancelled SHALL change no attempts.

#### Scenario: Attempts at the start
- **WHEN** a game starts
- **THEN** every player has 2 attempts left

#### Scenario: Failed vote spends an attempt
- **GIVEN** Esteban, Ana and Luis each have 2 attempts
- **WHEN** a vote proposed by Esteban fails
- **THEN** Esteban has 1 attempt left, and Ana and Luis still have 2

#### Scenario: Another player's failed vote gives an attempt back
- **GIVEN** Esteban has 1 attempt left and Ana has 2
- **WHEN** a vote proposed by Ana fails
- **THEN** Esteban has 2 attempts left and Ana has 1

#### Scenario: Attempts recover from zero
- **GIVEN** Esteban has 0 attempts left and Ana has 2
- **WHEN** a vote proposed by Ana fails
- **THEN** Esteban has 1 attempt left

#### Scenario: AI players have no attempts
- **WHEN** a game with an AI player starts
- **THEN** the AI player has 0 attempts left and every other player has 2

#### Scenario: A failed vote gives AI players nothing
- **GIVEN** Esteban, Ana and an AI player are playing, and Esteban has 2 attempts
- **WHEN** a vote proposed by Esteban fails
- **THEN** the AI player still has 0 attempts

### Requirement: Open vote in the game state
The `vote` of the game state SHALL carry its proposer, how many players have voted (the proposer included), how many players who are not AI players are still in the game, the whole seconds left, and the viewer's own vote (`end`, `continue` or null). It SHALL NOT reveal the other players' votes.

#### Scenario: Each player sees their own vote
- **GIVEN** Esteban, Ana and Luis are playing and Esteban proposed ending the game
- **WHEN** Ana and Esteban receive `game_state`
- **THEN** both see proposer Esteban, 1 of 3 voted and up to 30 seconds left; Ana's own vote is null and Esteban's is `end`

#### Scenario: Votes stay secret
- **GIVEN** Esteban proposed ending the game and Ana voted to keep playing
- **WHEN** Luis receives `game_state`
- **THEN** it shows 2 of 3 voted and does not say what Ana voted

#### Scenario: AI players not counted
- **GIVEN** Esteban, Ana, Luis and an AI player are playing and Esteban proposed ending the game
- **WHEN** Ana receives `game_state`
- **THEN** it shows 1 of 3 voted

### Requirement: Voting
While a vote is open, every player still in the game other than the proposer and other than AI players SHALL vote once by sending `vote_end` with `end` set to `true` (end the game) or `false` (keep playing). AI players SHALL NOT vote. A vote SHALL NOT be changed. After each accepted vote the system SHALL send `game_state` to every player still in the game, unless the vote settles.

#### Scenario: A player votes
- **GIVEN** Esteban, Ana, Luis and Marta are playing and Esteban proposed ending the game
- **WHEN** Ana sends `vote_end` with `end` false
- **THEN** every player receives `game_state` showing 2 of 4 players have voted, and the vote is still open

#### Scenario: AI player does not vote
- **GIVEN** Esteban, Ana and an AI player are playing and Esteban proposed ending the game
- **WHEN** the vote stays open for 10 seconds without Ana voting
- **THEN** no vote from the AI player is recorded

### Requirement: Settling a vote
A vote SHALL pass when the votes to end are a strict majority of the players still in the game who are not AI players, that is at least floor(n / 2) + 1 of those n players. It SHALL fail on a tie or a majority to keep playing. The system SHALL settle the vote as soon as its result can no longer change, without waiting for the remaining votes.

#### Scenario: Majority ends the game
- **GIVEN** Esteban, Ana and Luis are playing and Esteban proposed ending the game
- **WHEN** Ana votes to end
- **THEN** the vote passes at once, before Luis votes

#### Scenario: Tie keeps the game going
- **GIVEN** Esteban, Ana, Luis and Marta are playing, Esteban proposed ending the game and Ana voted to end
- **WHEN** Luis and Marta vote to keep playing
- **THEN** the vote fails

#### Scenario: Two players must agree
- **GIVEN** Esteban and Ana are playing and Esteban proposed ending the game
- **WHEN** Ana votes to keep playing
- **THEN** the vote fails

#### Scenario: Result decided early
- **GIVEN** Esteban, Ana, Luis and Marta are playing and Esteban proposed ending the game
- **WHEN** Ana and Luis vote to keep playing
- **THEN** the vote fails at once, before Marta votes

#### Scenario: AI players left out of the majority
- **GIVEN** Esteban, Ana and two AI players are playing and Esteban proposed ending the game
- **WHEN** Ana votes to end
- **THEN** the vote passes with 2 of 2 votes to end

#### Scenario: Alone against the AI
- **GIVEN** Esteban is playing against one AI player
- **WHEN** Esteban proposes ending the game
- **THEN** the vote passes at once with 1 of 1 votes to end, and the game ends as a passed vote does

### Requirement: Vote time limit
A vote SHALL close 30 seconds after it was proposed if it has not settled. Players who are not AI players and have not voted by then SHALL count as votes to keep playing, and the vote SHALL then be settled.

#### Scenario: Silent players keep the game going
- **GIVEN** Esteban, Ana and Luis are playing, Esteban proposed ending the game and nobody else voted
- **WHEN** 30 seconds pass
- **THEN** the vote fails with 1 vote to end and 2 to keep playing

#### Scenario: Early close stops the clock
- **GIVEN** a vote passed or failed before its 30 seconds were up
- **WHEN** the 30 seconds pass
- **THEN** nothing happens and nobody receives a message

#### Scenario: AI players are not counted as silent
- **GIVEN** Esteban, Ana and an AI player are playing, Esteban proposed ending the game and Ana did not vote
- **WHEN** 30 seconds pass
- **THEN** the vote fails with 1 vote to end and 1 to keep playing

### Requirement: Leaving during a vote
When a voter leaves during a vote, their vote SHALL no longer count and the majority SHALL be computed over the players still in the game who are not AI players, which can settle the vote. When the proposer leaves, the vote SHALL be cancelled with no change to attempts, and the turn SHALL pass as for any player who leaves. When only one player is left, the last player standing rule SHALL apply instead.

#### Scenario: Voter leaves and the vote settles
- **GIVEN** Esteban, Ana, Luis and Marta are playing, Esteban proposed ending the game, Ana voted to end and Luis voted to keep playing
- **WHEN** Luis leaves
- **THEN** the vote passes with 2 of 3 players voting to end

#### Scenario: Proposer leaves
- **GIVEN** Esteban, Ana and Luis are playing, Esteban proposed ending the game with 2 attempts and Ana comes after him
- **WHEN** Esteban leaves
- **THEN** the vote is cancelled, it is Ana's turn, and Ana and Luis still have 2 attempts

#### Scenario: Last player during a vote
- **GIVEN** Esteban and Ana are playing and Esteban proposed ending the game
- **WHEN** Ana leaves
- **THEN** the game ends with reason `last_player` and Esteban as the only winner

#### Scenario: Voter leaves a game with an AI player
- **GIVEN** Esteban, Ana, Luis and an AI player are playing, Esteban proposed ending the game, Ana voted to end and Luis voted to keep playing
- **WHEN** Luis leaves
- **THEN** the vote passes with 2 of 2 votes to end, the AI player not counted
