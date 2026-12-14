# Proposal

## Why

Players can only play against other people, so a user alone has no game. A trained neural network opponent would fix that, but production must stay at zero cost and runs on a quarter of a vCPU, so the network has to be trained offline, at no cost, and delivered as small model files the backend can run. This change builds that training pipeline; the in-game opponent is the separate change `add-play-vs-ai`.

## What Changes

- Add a new top-level app, `training/` (Python), next to `backend/` and `frontend/`, that trains the opponent offline on the owner's CPU, with free Kaggle sessions as optional extra compute. Nothing in it runs in Azure.
- A vectorized (tensor) copy of the game rules that plays thousands of games at once. It shares the same rule test cases as `backend/app/games/board.py`, so the training rules cannot drift from the server's.
- A neural network with a policy head (where to mark), a value head (who is likely to win, one value per seat) and an auxiliary score-margin head. The input is encoded from the mover's view, with seats in turn order relative to the mover and room for up to 5 players. It works on any board from 8x8 to 30x30.
- Training by self-play from scratch (Gumbel AlphaZero style), with no hand-written strategy, following a curriculum of small boards up to 16x16; the network is expected to carry what it learns to larger boards, and the evaluation checks it on boards up to 30x30. 1 vs 1 only in this change.
- The search is used only in training, as a teacher. In production every move comes from the network alone (its outputs plus the level's sampling settings).
- Self-play includes games against weak and earlier opponents (the random player, earlier checkpoints), so the network learns to answer the unusual moves weak players make; only the network's own moves become training targets.
- Checkpoints kept along the way, checkpoint and replay buffer saved so a session can resume the previous one, and a gate: a new checkpoint becomes the best only if it beats the current best, both playing with the network alone as production does.
- An evaluation suite that regularly measures the network alone, as production plays, against fixed opponents on small, medium and large boards.
- An Elo ladder per board-size bucket, anchored on a uniform random player at 0, measured with the same move-sampling settings production will use. It is used to pick the Easy, Medium, Hard and Very Hard models.
- Export of the chosen checkpoints to ONNX, each with a manifest that states the model format version, the input planes, the outputs and the board sizes it was trained on.
- A spike before the full training run: the inference time and memory of an exported network on 0.25 vCPU / 0.5 GiB.
- Pull-request checks and the deployment from `main` also run the `training/` tests.

## Capabilities

### New Capabilities
- `ai-training`: the offline pipeline that produces opponent models: rules equivalence with the server, self-play, curriculum, checkpoints and resume, the promotion gate, the evaluation of the network alone and the Elo ladder.
- `ai-model-format`: the contract between a trained model and the program that runs it: input encoding, outputs, the ONNX file and its manifest, and versioning.

### Modified Capabilities
- `deployment`: pull-request checks, and the tests that gate a deployment from `main`, also run the `training/` test suite.

## Impact

- New `training/` app with its own dependencies (PyTorch for training, ONNX export), managed with `uv` like the backend. The backend does not depend on it.
- `.github/workflows/ci.yml` (and the test step that gates deployment) runs the training tests; CPU-only PyTorch keeps that job free on GitHub-hosted runners.
- Training runs on the owner's laptop. Kaggle notebooks (private, about 30 GPU hours a week, sessions of about 12 hours) are optional extra compute; neither costs money.
- Output: three `.onnx` models with manifests and an Elo ladder report, consumed by `add-play-vs-ai`. No production change in this change.
