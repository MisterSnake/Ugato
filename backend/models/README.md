# AI models

The models of the AI opponent, read by the backend at its first connection
(`AI_MODELS_DIR` overrides this folder):

- `levels.json`: the level table made by `training/` (`ai-model-format`): for
  `easy`, `medium` and `hard`, a list of AIs with their sampling settings per
  board size, plus the `backup` model.
- `<model>.onnx` and its manifest `<model>.json` for every model the table
  names.

With no `levels.json`, or no usable backup model, games against the AI are off
and the lobby hides "Play vs AI". How to add, replace or remove the models is in
`docs/DEPLOYMENT.md`.

The folder currently holds the preview set (`preview470`, an intermediate
checkpoint listed under every level and as the backup, with no measured Elo).
It is replaced by the trained set from the training pipeline, deleting
`preview470.*`.
