# Ugato backend

FastAPI app, Python 3.14, managed with `uv`.

## Run

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

The server listens on port 8000.

**Run a single worker. Do not use `--workers`.** Games are kept in process
memory, so with several workers each one would have its own list of games and
game names would no longer be unique. A restart removes every game.

## Test

```bash
./.venv/Scripts/python.exe -m pytest -q
```

## Configuration

These variables are read from the environment.

| Variable | Default | Meaning |
|---|---|---|
| `APP_VERSION` | `dev` | The version `GET /api/health` reports. A deployed backend carries the full git commit SHA it was built from. |
| `AI_MODELS_DIR` | `backend/models` | Folder of the AI models: `levels.json` (the level table from `training/`) and, for each model it names, `<model>.onnx` with its manifest `<model>.json`. Without a usable backup model, games against the AI are off (`aiAvailable` false). Read once, at the first connection. |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated origins (scheme, host and optional port, with no trailing slash) that may use the backend, both through CORS and through the WebSocket. Spaces and empty entries are ignored. Setting it replaces the default. |

## HTTP

`GET /api/health` returns `{"status": "ok", "version": "dev"}`, with the value of
`APP_VERSION` as `version`.

Cross-origin requests are allowed only from the allowed origins: the response to
any other origin has no `Access-Control-Allow-Origin` header.

## WebSocket protocol: `/api/ws`

A handshake with an `Origin` header that is not an allowed origin is rejected
(HTTP 403, close code 1008) before the connection is accepted. A handshake
without `Origin` is accepted: browsers always send it, so this only concerns
other clients.

In development the page connects through the Vite proxy, and the browser sends
`Origin: http://localhost:5173`. A page opened under another address, such as
`http://127.0.0.1:5173`, needs that origin in `ALLOWED_ORIGINS`.

Messages are JSON objects sent as text frames. A connection can be in at most
one game at a time, either as its host (the creator) or as a joined player.

A game is `waiting` until its last seat is taken, or until its host starts it
early (see [Waiting timeout](#waiting-timeout)), and then `playing`.

**Before the start**, a game lives only while its host's connection is open:
cancelling or disconnecting (refresh, tab close, network loss) removes it, frees
its name and sends `game_closed` to every joined player. So does a wait alert
that the host leaves unanswered, after which the server also closes the host's
connection; the host can instead start the game early with the players present.
See [Waiting timeout](#waiting-timeout). A joined player leaves
with `leave_game` or by disconnecting, which frees their name and color in that
game. `cancel_game`, `leave_game` and `game_closed` all leave the connection
open, so the same connection can then create or join another game. Whenever a
player joins or leaves, every other connection in that game, host included,
receives `game_updated`. The one that joined gets `game_joined` instead, and the
one that left with `leave_game` gets `game_left`.

**After the start, the host has no special role.** The host plays like everyone
else, so their leaving or disconnecting does not close the game, and
`cancel_game` changes nothing (it is still answered with `game_cancelled`). See
[Playing a game](#playing-a-game).

A connection that sends `subscribe_lobby` receives a `games_list` right away, and
a new one whenever a game is created, cancelled, removed by a disconnect before
its start, started or ended, and whenever a player joins or leaves one,
including during play. Each `games_list` is the full list, not a
change to the previous one. The subscription lasts until the connection closes,
including while the connection is in a game. Subscribing again only sends a
fresh list. When the connection that acted is subscribed, its confirmation
(`game_created`, `game_cancelled`, `game_joined` or `game_left`) arrives before
the updated list.

### Waiting timeout

Every game that has not started has a wait counter of 5 minutes, kept by the
server and never sent to anyone.

- **Running**: the counter starts when the game is created and runs while no
  wait alert is open. Players joining or leaving do not change it. It stops for
  good when the game starts or is removed.
- **Alert**: when it reaches 0, the host alone gets `wait_alert`. The joined
  players get nothing. The alert lasts 60 seconds.
- **Keep waiting**: `keep_waiting` closes the open alert, restarts the counter
  at 5 minutes and gets `wait_cleared`. Without an open alert, or from a joined
  player, it gets no reply.
- **Start early**: once at least one wait alert was sent for the game, the host
  may send `start_game` while it has 2 or more players, alert open or not. The
  game's `maxPlayers` becomes the number of players and it starts as described
  in [Playing a game](#playing-a-game). Any open alert closes.
- **Cancel**: `cancel_game` during the alert cancels the game as usual. The
  connection stays open.
- **Filling up**: if the last seat is taken during the alert, the game starts as
  usual and the alert closes with no message.
- **Grace window**: an answer (`keep_waiting`, `start_game` or `cancel_game`)
  that arrives within 500 ms after the alert ends is accepted.
- **Unanswered**: the server removes the game as a cancel does (its name is
  freed, every joined player gets `game_closed` and the lobby is updated), then
  sends `wait_expired` to the host and closes the host's connection with close
  code 4001.

### Playing a game

- **Start**: when the last seat is taken, the server shuffles the players into a
  turn order and sends `game_started` to all of them. Messages go out in this
  order: `game_joined` to the joiner, `game_updated` to the others,
  `game_started` to everyone, and then the new `games_list`. An early start by
  the host (see [Waiting timeout](#waiting-timeout)) first sets `maxPlayers` to
  the number of players and sends `game_updated` to everyone instead. Every
  game then begins with a [preparation](#preparation): nobody can move until
  play begins.
- **Turns**: the current player marks an empty cell with `mark_cell`. Every
  accepted `mark_cell` or `choose_u` sends `game_state` to every player still in
  the game.
- **Scoring**: a U is 5 enabled cells of one player in the U pentomino shape,
  opening to any of four sides; the notch is ignored. A mark that completes one U
  scores it and disables its cells. A mark that completes several keeps the turn,
  in the `choose` phase, until the player picks one with `choose_u`.
- **Leaving**: `leave_game` (rejected during the [preparation](#preparation)), a
  disconnect or an expulsion for inactivity (see
  [Inactivity](#inactivity)) removes the player from the turn order. Their cells and score stay, but they cannot win. If they had the turn it
  passes, and a pending choice scores nothing. The others get `game_state`, or
  just `game_over` if only one of them is left. During a vote, see
  [Voting to end the game](#voting-to-end-the-game).
- **End**: when no cell is empty after a turn (`board_full`), the remaining
  players with the highest score win; the `game_state` of that last move arrives
  first. When one player is left (`last_player`), they win. When a vote to end
  passes (`vote`), the remaining players with the highest score win. When only
  one player is left during the preparation (`abandoned`), nobody wins. The
  server sends `game_over`, removes the game, and frees its name and its
  connections.

### Preparation

Every started game, full or started early, begins with a preparation of 30
seconds, counted by the server from `game_started`. The board and the turn order
are shown, but nobody plays yet.

- **State**: `game_started` and every `game_state` carry `preparation` while it
  lasts, and `null` once play has begun. See [Game state](#game-state).
- **Ready**: each player still in the game can send `player_ready` once. It
  cannot be undone. Every accepted one sends `game_state` to everyone. A repeat,
  one after play began or one outside a started game gets no reply.
- **Play begins** when the 30 seconds run out, or as soon as every player still
  in the game is ready, whichever comes first. Everyone gets `game_state` with
  `preparation` `null`, and the first player's clock and inactivity counter
  start then.
- **Blocked**: `mark_cell`, `choose_u`, `propose_end` and `leave_game` are
  rejected with `game_preparing`, and the player stays in the game.
- **Disconnects**: a player whose connection closes leaves as in the rest of the
  game, and the countdown goes on without restarting. The others get
  `game_state` with the new `ready` and `total`, or with `preparation` `null` if
  everyone left is ready. If only one player is left, they get `game_over` with
  reason `abandoned`, empty `winners` and every score at 0, and the game is
  removed.

### Turn timer

A game is created with one of these modes. The first number is the starting
time and the second the increment, in seconds.

| `timer` | Mode | Start | Increment |
|---|---|---|---|
| `none` | No timer | no clocks | |
| `slow` | Slow 60-15 | 60 | 15 |
| `normal` | Normal 30-10 | 30 | 10 |
| `fast` | Fast 10-5 | 10 | 5 |

With `none`, nothing below applies: nobody can run out of time. In a timed game
every player has their own clock, and the server alone decides the time.

- **Running**: all clocks start at the mode's starting time, and the first
  player's runs once play begins, after the [preparation](#preparation). A clock
  runs only on its player's turn, in the `mark` phase,
  with no vote open and no preparation.
- **Increment**: a turn that ends with a move (a mark that completes at most one
  U, or a choice) adds the increment to what is left. There is no upper limit.
- **Running out**: the turn is lost with no mark and no increment, the player's
  clock goes back to the starting time and the turn passes. Everyone still in the
  game gets `turn_timed_out` and then `game_state`.
- **Choose clock**: when a mark completes several Us, the player's clock stops
  and a choose clock of `ceil(increment / 2) * (n - 1)` seconds starts, for `n`
  candidates. Unused choose time is lost. If it runs out, the server chooses the
  first candidate: the player scores and gains the increment, and everyone gets
  `game_state`.
- **Votes**: the proposer's clock does not run while the vote is open, and
  resumes from the same value if it fails.
- **Leaving**: if the current player leaves, their clock stops, any choose clock
  is dropped and the next player's clock runs.
- **Grace window**: the server acts on a clock 500 ms after it reaches 0, so a
  move that arrives within that time is accepted. A clock never shows less than
  0. A move that arrives after the turn was lost gets `not_your_turn`.

### Inactivity

Every player of a started game, whatever its timer mode, has an inactivity
counter of 60 seconds, kept by the server and never sent to anyone.

- **Running**: the counter runs only on its player's turn, in the `mark` or
  `choose` phase, with no vote open, no [preparation](#preparation) and no alert
  open for that player, so the first one starts when play begins. At every
  other moment it keeps its value.
- **Reset**: a turn that ends with a move of the player's own (a mark that
  completes at most one U, or a `choose_u`) puts it back to 60 seconds. A turn
  lost to the clock, or a U chosen by the server, leaves it frozen: it resumes
  from the same value on the player's next turn.
- **Alert**: when it reaches 0, that player alone gets `inactivity_alert`. The
  alert lasts 20 seconds whatever happens to the turn. A player is alerted on
  every turn of theirs in which their counter reaches 0, however many alerts
  they received earlier in the game.
- **Answer**: `still_here` closes the open alert, puts the counter back to 60
  seconds and gets `inactivity_cleared`. An answer within the grace window of
  500 ms after the alert ends is accepted. Without an open alert, or without a
  started game, `still_here` gets no reply.
- **Expulsion**: the player is expelled when their alert ends unanswered, or
  when their counter reaches 0 a second time in the same turn. They leave the game like a player who
  leaves, get `removed_for_inactivity`, and the server closes their connection
  with close code 4000. Everyone still in the game gets `player_removed` and then
  `game_state`, or just `game_over` if only one of them is left.

### Voting to end the game

- **Proposing**: on their turn, in the `mark` phase, a player with attempts left
  opens a vote with `propose_end`, and counts as voting to end. Everyone gets
  `game_state` with the `vote`. Until it closes, `mark_cell` and `choose_u` are
  rejected with `vote_pending`.
- **Voting**: every other player still in the game votes once with `vote_end`.
  A vote cannot be changed. While the vote stays open, each accepted one sends
  `game_state` to everyone. Nobody learns what the others voted.
- **Result**: the vote passes when the votes to end are a strict majority of the
  players still in the game (`floor(n / 2) + 1`), so a tie keeps the game going.
  It closes as soon as its result can no longer change.
- **Time limit**: a vote lasts at most 30 seconds. When time runs out, the votes
  still missing count as "continue".
- **Passed**: everyone gets `game_over` with reason `vote`, with no `game_state`
  before it.
- **Failed**: everyone gets `vote_failed` and then `game_state`. It is still the
  proposer's turn, in the `mark` phase. When a vote fails before everyone has
  voted, `vote_failed` counts only the votes cast.
- **Attempts**: each player starts with 2. When a vote fails, its proposer loses
  1 and every other player still in the game gets 1 back, up to 2. A vote that
  passes or is cancelled changes none.
- **Leaving during a vote**: a leaving voter's vote is dropped and the majority
  is computed over the players still in, which can settle the vote. If the
  proposer leaves, the vote is cancelled (no `vote_failed`) and the turn passes.
  If only one player is left, the game ends with reason `last_player`.

### Games against the AI

- **Starting**: `create_ai_game` starts a 1 vs 1 game against an AI player at
  once: the user's next message is `game_started`, with no `game_created`, no
  waiting room and no wait alert. This `game_started` also carries `game`, the
  game's summary (as in `game_created`), which gives the AI player's color. The turn order is random, and the usual
  [preparation](#preparation) follows. Every lobby subscriber gets a
  `games_list` when it starts and when it ends.
- **The AI player**: named after its difficulty (`AI (Easy)`, `AI (Medium)`,
  `AI (Hard)`, `AI (Very Hard)`), with a random color other than the user's, and `ai: true` in
  game summaries. It has no connection. It gets ready 0.5 to 1.5 seconds after
  the start, and marks or chooses 0.5 to 1.5 seconds after its turn or choice
  begins (later only if its model is slow; always within 5 seconds). Its
  decisions come from a neural network picked among the level's AIs for the
  whole game; if the model fails it uses the backup model, and if that fails
  too, a random legal move (logged as an error).
- **Votes**: AI players never propose or vote, start with 0 attempts and gain
  none, and no vote counts them: the majority, `total` and the silent votes at
  the time limit only count players who are not AI players. Alone against the
  AI, `propose_end` passes at once and the game ends by score.
- **Leaving**: after the preparation, `leave_game`, a closed connection or an
  inactivity expulsion ends the game with the AI player as the winner
  (`last_player`). A connection closed during the preparation abandons it.
- **In the lobby**: a game whose players still in it are exactly one user and
  one or more AI players is a game against the AI. Its `name` is an internal
  id longer than any game name a user can choose, so it never takes a name;
  `join_game` with it gets `game_in_progress`.

### Client to server

| `type` | Fields |
|---|---|
| `subscribe_lobby` | none |
| `create_game` | `username`, `color`, `gameName`, `maxPlayers` (optional, default 2), `boardWidth`, `boardHeight`, `timer` (optional, default `none`) |
| `create_ai_game` | `username`, `color`, `difficulty` (`easy`, `medium`, `hard` or `very_hard`), `boardWidth`, `boardHeight`, `timer` (optional, default `none`). See [Games against the AI](#games-against-the-ai). |
| `cancel_game` | none. Only a host's game that has not started is cancelled. |
| `join_game` | `gameName` (matched ignoring case and surrounding whitespace), `username`, `color` |
| `leave_game` | none. Before the start only a joined player leaves; a host uses `cancel_game`. After the start any player leaves, host included, except during the [preparation](#preparation), when it gets `game_preparing`. |
| `mark_cell` | `row` (0 to `boardHeight` - 1), `col` (0 to `boardWidth` - 1) |
| `choose_u` | `index` in the `candidates` of the last state |
| `propose_end` | none. Opens a vote to end the game. |
| `vote_end` | `end`: boolean, `true` to end the game, `false` to keep playing |
| `still_here` | none. Answers an open inactivity alert. See [Inactivity](#inactivity). |
| `player_ready` | none. Declares this player ready during the preparation. See [Preparation](#preparation). |
| `keep_waiting` | none. Answers an open wait alert. See [Waiting timeout](#waiting-timeout). |
| `start_game` | none. Starts the hosted waiting game early with the players present. See [Waiting timeout](#waiting-timeout). |

Field rules:

- `username` and `gameName`: trimmed, then 3-20 printable characters. Game names
  are unique ignoring case.
- `color`: `red`, `blue`, `yellow`, `green`, `orange` or `purple`.
- `maxPlayers`: integer from 2 to 5.
- `boardWidth` and `boardHeight`: integers from 8 to 30, width >= height.
- `timer`: `none`, `slow`, `normal` or `fast`. It cannot be changed later. See
  [Turn timer](#turn-timer).

### Server to client

| `type` | Fields |
|---|---|
| `game_created` | `game`: `{name, maxPlayers, boardWidth, boardHeight, timer, status, players: [{name, color, ai}]}`. `ai` is true for an AI player. `timer` is the game's timer mode. `status` is `waiting` or `playing`. For a game in progress, `players` lists only those still in it, in join order. |
| `game_cancelled` | none. Also sent when there was no game to cancel. |
| `game_joined` | `game`: same fields as in `game_created`. `players` is in join order, host first. |
| `game_left` | none. Also sent when the connection had not joined a game. |
| `game_updated` | `game`: same fields as in `game_created`, after a player joined or left |
| `game_closed` | none. The host cancelled or disconnected before the start, or left a wait alert unanswered; this connection is no longer in a game. |
| `games_list` | `games`: list of games, each with the same fields as `game` in `game_created`. Waiting games come first, then games in progress, then [games against the AI](#games-against-the-ai) whatever their status; each group is newest first. `aiAvailable`: whether `create_ai_game` can start a game. |
| `game_started` | `state`: see [Game state](#game-state). For a game against the AI, also `game`: same fields as in `game_created`. |
| `game_state` | `state`: see [Game state](#game-state). Sent after a move, a proposal or a vote, after a vote failed, after a player left or was expelled, after a clock ran out, after a player got ready and when play begins. |
| `vote_failed` | `proposer`, `endVotes`, `continueVotes`. A vote to end failed; a `game_state` follows. |
| `turn_timed_out` | `player`: who ran out of time and lost the turn. A `game_state` follows. |
| `inactivity_alert` | `seconds`: how long the alert waits for `still_here` (20). Sent only to the idle player. |
| `inactivity_cleared` | none. The alert was answered in time. |
| `removed_for_inactivity` | none. This player was expelled for inactivity; the server then closes the connection with code 4000. |
| `wait_alert` | `seconds`: how long the alert waits for an answer (60). Sent only to the host of a waiting game. |
| `wait_cleared` | none. The wait alert was answered with `keep_waiting` in time. |
| `wait_expired` | none. The wait alert went unanswered and the game was removed; the server then closes the connection with code 4001. |
| `player_removed` | `player`: who was expelled for inactivity. A `game_state` follows, or only `game_over`. |
| `game_over` | `winners` (names; several make a draw), `scores` (`{name: points}`, every player), `reason` (`board_full`, `last_player`, `vote` or `abandoned`; `winners` is empty for `abandoned`), `board` (the final one, as in the game state). This connection is no longer in a game. |
| `error` | `code`, plus `field` for input errors |

### Game state

Players are identified by name. Colors are not repeated here: take them from the
`players` of the last `game_joined` or `game_updated` before `game_started`, which
lists everyone.

| Field | Value |
|---|---|
| `board` | `boardHeight` rows of `boardWidth` cells; each is `null` or `{owner, disabled}` |
| `turnOrder` | every player's name, in turn order |
| `currentPlayer` | whose turn it is |
| `phase` | `mark` or `choose` |
| `scores` | `{name: points}`, every player |
| `leftPlayers` | names of those who left, in turn order |
| `lastMove` | `{row, col}` of the last cell marked, or `null` |
| `candidates` | only for the current player in the `choose` phase: a list of Us, each 5 `{row, col}`, in a stable order |
| `endProposalsLeft` | `{name: attempts}`, every player: the proposals to end each one has left |
| `vote` | the open vote, or `null`: see below |
| `timer` | the timer mode: `none`, `slow`, `normal` or `fast` |
| `clocks` | `{name: milliseconds}`, every player: the time left on each clock when the message is sent, as integers. `null` for `none`. See [Turn timer](#turn-timer). |
| `chooseMsLeft` | the milliseconds left on the choose clock when the message is sent, or `null` when it is not running |
| `preparation` | the [preparation](#preparation) while it lasts, or `null` once play has begun: see below |

The `vote` object differs per recipient only in `yourVote`:

| Field | Value |
|---|---|
| `proposer` | who proposed ending the game |
| `voted` | how many players have voted, the proposer included |
| `total` | how many players who are not AI players are still in the game |
| `secondsLeft` | whole seconds left, rounded up |
| `yourVote` | `end`, `continue` or `null` if this player has not voted |

The `preparation` object differs per recipient only in `youReady`. It never says
which other players are ready.

| Field | Value |
|---|---|
| `secondsLeft` | whole seconds left, rounded up |
| `ready` | how many players still in the game are ready |
| `total` | how many players are still in the game |
| `youReady` | whether this player is ready |

### Error codes

The socket stays open after every error, and only one error is reported per
request. `already_in_game` is always checked first.

- `create_game`: `invalid_username`, `invalid_color`, `invalid_game_name`,
  `invalid_max_players`, `invalid_board`, `invalid_timer`, then `name_taken`.
- `create_ai_game`: `ai_unavailable`, `invalid_username`, `invalid_color`,
  `invalid_difficulty`, `invalid_board`, `invalid_timer`, then
  `username_taken` (the username is the AI player's name, ignoring case).
- `join_game`: `invalid_username`, `invalid_color`, `game_not_found`,
  `game_in_progress`, `game_full`, `username_taken`, then `color_taken`. A
  missing or non-text `gameName` is reported as `game_not_found`.
- `mark_cell`: `game_not_started`, `game_preparing`, `not_your_turn`,
  `vote_pending`, `choice_pending`, `cell_out_of_bounds`, then `cell_taken`.
- `choose_u`: `game_not_started`, `game_preparing`, `not_your_turn`,
  `vote_pending`, `no_choice_pending`, then `invalid_choice`.
- `propose_end`: `game_not_started`, `game_preparing`, `not_your_turn`,
  `vote_pending`, `choice_pending`, then `no_proposals_left`.
- `leave_game`: `game_preparing`, only in a started game during its preparation.
- `vote_end`: `game_not_started`, `no_vote_pending`, `proposer_cannot_vote`,
  `already_voted`, then `invalid_vote`.
- `start_game`: `start_unavailable`, then `not_enough_players`. A rejected
  `start_game` leaves the game and any open alert unchanged.

| `code` | `field` | Meaning |
|---|---|---|
| `invalid_username` | `username` | Username fails the name rules |
| `invalid_color` | `color` | Color is not one of the six allowed values |
| `invalid_game_name` | `gameName` | Game name fails the name rules |
| `invalid_max_players` | `maxPlayers` | Max players is outside 2-5 |
| `invalid_board` | `board` | Board size is out of range or height > width |
| `invalid_timer` | `timer` | Timer is not one of the four modes |
| `invalid_difficulty` | `difficulty` | Difficulty is missing or not `easy`, `medium`, `hard` or `very_hard` |
| `ai_unavailable` | none | No AI model is loaded, so games against the AI are off |
| `name_taken` | `gameName` | Another game already uses this name |
| `game_not_found` | `gameName` | No game has this name |
| `game_in_progress` | `gameName` | The game has already started |
| `game_full` | `gameName` | The game already has `maxPlayers` players |
| `username_taken` | `username` | A player in that game uses this name, ignoring case (for `create_ai_game`, the AI player's name) |
| `color_taken` | `color` | A player in that game uses this color |
| `game_not_started` | none | This connection is not in a started game |
| `game_preparing` | none | The game is in its preparation and play has not begun |
| `not_your_turn` | none | Another player has the turn |
| `choice_pending` | none | A U must be chosen before anything is marked |
| `cell_out_of_bounds` | none | `row` or `col` is missing, not an integer or outside the board |
| `cell_taken` | none | The cell is not empty: it is owned, even by a player who left |
| `no_choice_pending` | none | There is no U to choose |
| `invalid_choice` | none | `index` is missing, not an integer or out of range |
| `vote_pending` | none | A vote to end the game is open |
| `no_proposals_left` | none | This player has no proposals to end left |
| `no_vote_pending` | none | There is no open vote |
| `proposer_cannot_vote` | none | The proposer already counts as voting to end |
| `already_voted` | none | This player has already voted, and votes cannot change |
| `invalid_vote` | none | `end` is missing or not a boolean |
| `start_unavailable` | none | This connection hosts no waiting game, or no wait alert was sent for it yet |
| `not_enough_players` | none | The game has fewer than 2 players |
| `already_in_game` | none | This connection is already in a game, as host or player |
| `invalid_message` | none | Binary frame, malformed JSON or unknown `type` |
