# Encoding fixtures

Each JSON file is a game position and the `board` input tensor a model must
receive for it (`ai-model-format`, format version 1). Every encoder of
positions for a model runs all of them: the training pipeline's here, and the
backend's from its copy of this folder, which must stay byte-for-byte
identical.

```json
{
  "name": "file name without .json",
  "description": "what the fixture checks",
  "position": {
    "board": ["Ab..", "....", "...."],
    "turnOrder": ["A", "B"],
    "mover": "A",
    "scores": { "A": 0, "B": 0 },
    "leftPlayers": []
  },
  "expected": {
    "shape": [24, 3, 4],
    "planes": [["1000", "0000", "0000"], 0, "... 24 entries ..."]
  }
}
```

- `board` uses the rule cases' notation: `.` empty, an uppercase letter a live
  cell of that player, a lowercase letter a disabled cell of that player.
- `turnOrder` is the full turn order, players who left included; `mover` is
  the player about to move.
- Each entry of `planes` is either one string of `0` and `1` per row, or a
  number that fills the whole plane. Compare with a tolerance of `1e-6`.
