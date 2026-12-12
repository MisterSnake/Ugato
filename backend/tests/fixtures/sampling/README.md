# Sampling fixtures

Each JSON file gives move probabilities, a near-best band and the moves the
band must keep: every legal move whose probability is at least `band` times
the best legal probability (inclusive, with a relative tolerance of `1e-6`
for float rounding). The ladder of the training pipeline
and the backend's AI player both run every fixture; the backend's copy of this
folder must stay byte-for-byte identical.

```json
{
  "name": "file name without .json",
  "description": "what the fixture checks",
  "probabilities": [0.94, 0.03, 0.02, 0.01],
  "legal": [true, true, true, true],
  "band": 0.8,
  "kept": [0]
}
```

- `probabilities` has one entry per cell; `legal` (optional, all legal when
  absent) marks the empty cells. Illegal cells are never kept, and do not
  count as the best.
- The band is a ratio, so it keeps the same moves whether the probabilities
  are renormalized over the legal cells or not.
- `kept` lists the indexes of the kept moves in increasing order.
