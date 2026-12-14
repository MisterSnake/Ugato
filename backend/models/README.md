# AI models

The models of the AI opponent, read by the backend at its first connection
(`AI_MODELS_DIR` overrides this folder):

- `levels.json`: the level table made by `training/` (`ai-model-format`): for
  `easy`, `medium`, `hard` and `very_hard`, a list of AIs with their sampling settings per
  board size, plus the `backup` model.
- `<model>.onnx` and its manifest `<model>.json` for every model the table
  names.

With no `levels.json`, or no usable backup model, games against the AI are off
and the lobby hides "Play vs AI". How to add, replace or remove the models is in
`docs/DEPLOYMENT.md`.

The folder currently holds a preview set: 9 `v5_ckpt_*` models from the noisy
ladder over `runs/v5` (stage 0 and stage 1, boards up to 12x12), levels 16% of
the best rating apart: Easy (checkpoint 340), Medium (420), Hard (460, 480,
500) and Very Hard (620, 660, 692), plus the backup (`v5_ckpt_00380`). Every AI
plays with noise limited to the network's best options (after the opening, only
moves at least 40% as likely as the best one). The Elo of each AI per board size
and its sampling settings are in `levels.json`. It is replaced by a final set,
made with the same commands (`training/README.md`, "Elo ladder and levels").
