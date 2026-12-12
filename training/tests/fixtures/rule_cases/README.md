# Shared rule cases

Each JSON file is one case: a position, the moves played from it and what the
rules must give after each move. The same files run against the server's rules
(`backend/tests/games/test_rule_cases.py`) and against the training pipeline's
tensor engine (`training/tests/`). The training copy of this folder must stay
byte-for-byte identical to this one, so change both together; a test fails
otherwise. A rule change in the backend needs new cases here.

```json
{
  "name": "file name without .json",
  "description": "what the case checks",
  "players": ["R", "B"],
  "scores": { "R": 0, "B": 0 },
  "board": ["R.R.", "RR.."],
  "steps": [
    {
      "action": { "mark": [1, 2] },
      "expect": {
        "board": ["r.r.", "rrr."],
        "phase": "mark",
        "candidates": [],
        "scores": { "R": 1, "B": 0 },
        "gameOver": false,
        "currentPlayer": "B"
      }
    }
  ]
}
```

- `players` is the turn order, starting with the player to move. Names are one
  uppercase letter.
- `board` has one string per row. `.` is an empty cell, an uppercase letter a
  live cell of that player and a lowercase letter a disabled cell of that
  player.
- An action is `{"mark": [row, col]}` or `{"choose": index}`, always by the
  player whose turn it is.
- `candidates` lists the complete Us of a `choose` phase in the server's order,
  each as its `[row, col]` cells in the server's order; it is empty otherwise.
- `currentPlayer` is present while the game goes on; once it is over,
  `winners` (sorted) replaces it.
