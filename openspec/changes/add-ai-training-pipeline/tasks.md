# Tasks

Every implementation task follows the TDD cycle: (1) Red: write the failing test and run it to see it fail; (2) Green: write the minimal code that makes it pass; (3) Refactor: clean up with the suite green. Scaffolding, spikes and training runs carry no production code and say so.

## 1. Setup

- [ ] 1.1 Scaffolding (no production code): create `training/` with `pyproject.toml` and `uv.lock` (CPU-only PyTorch, `onnx`, `onnxruntime`, `numpy`, `pytest`), a package folder and an empty `tests/`. Verify: `uv run python -m pytest -q` runs from `training/` and reports no tests collected.
- [ ] 1.2 CI (no production code): add a training test job to `.github/workflows/ci.yml`, and to the tests that gate `deploy.yml`, using CPU-only PyTorch with a dependency cache. Update the job names in `docs/DEPLOYMENT.md` and add the `training/` commands to `CLAUDE.md`. Verify: a pull request shows the training job, and a deliberately failing training test fails the pull request checks.

## 2. Shared rule test cases

- [ ] 2.1 Rule fixture format: (1) Red: in `backend/tests/`, write a test that loads every rule case file (a position, a move and the expected cells, disabled cells, candidate Us in order, scores, next player, game over) and runs it against `board.py`/`match.py`; (2) Green: write the case files for a single U in each of the 4 orientations, a mark with no U, and a mark at the board edge; (3) Refactor the loader. Verify: `./.venv/Scripts/python.exe -m pytest -q` in `backend/` passes over every case.
- [ ] 2.2 More rule cases: (1) Red: add cases for a notch held by the opponent, two candidate Us (in the server's order), disabled cells that cannot be reused, and a last mark that fills the board while completing two Us; (2) Green: correct the cases until they match the server's real behavior; (3) Refactor. Verify: the backend suite passes over all cases.
- [ ] 2.3 Fixture copies: (1) Red: in `training/tests/`, write a test that fails when the training copy of the rule cases differs from the backend copy; (2) Green: add the copy; (3) Refactor. Verify: changing one byte in either copy fails the training suite.

## 3. Tensor game engine

- [ ] 3.1 U detection: (1) Red: test that the engine finds exactly the expected complete Us on the single-U rule cases; (2) Green: U detection by convolution with the four U kernels, notch weight 0; (3) Refactor. Verify: training tests pass on those cases.
- [ ] 3.2 Mark, score and disable: (1) Red: run every no-choice rule case through the engine's step; (2) Green: marking, scoring a single U, disabling its cells, passing the turn; (3) Refactor. Verify: all no-choice cases pass.
- [ ] 3.3 Choose phase: (1) Red: run the two-candidate cases, checking candidates in the server's order and the result of each choice; (2) Green: candidate listing and choice; (3) Refactor. Verify: those cases pass.
- [ ] 3.4 End of game: (1) Red: run the board-full cases, including the one that goes through the choose phase first; (2) Green: game-over detection and result (win or draw); (3) Refactor. Verify: those cases pass.
- [ ] 3.5 Batches of mixed sizes: (1) Red: test that one batch holding an 8x8 and a 12x10 game, padded with the board mask, gives the same results as each game alone; (2) Green: padding and masked legal moves; (3) Refactor. Verify: the test passes on CPU (and on GPU when one is available).

## 4. Model input and output contract

- [ ] 4.1 Encoder: (1) Red: write encoding fixture files (position as JSON, expected 24-plane tensor) for the `ai-model-format` scenarios (cell planes, constant planes, a player who left, unused seats, the other mover) and a test that runs them; (2) Green: the encoder; (3) Refactor. Verify: training tests pass on every encoding fixture.
- [ ] 4.2 Index decoding and symmetries: (1) Red: test `index = row * W + col` both ways, and that each of the 8 (square) or 4 (rectangular) symmetries maps a position and its policy back exactly; (2) Green: decoding and symmetry transforms; (3) Refactor. Verify: the tests pass, including the 10x8 scenario (cell (2, 3) at index 23).
- [ ] 4.3 Sampling fixtures: (1) Red: write fixtures of policy probabilities with a near-best band and the expected set of kept moves (including the forced-move case: 0.94 with an 80% band keeps one cell), and a test that runs them; (2) Green: the band selection used by the ladder; (3) Refactor. Verify: training tests pass on every sampling fixture. The backend uses the same fixtures in `add-play-vs-ai`.

## 5. Network

- [ ] 5.1 Shapes: (1) Red: test that the network accepts `[B, 24, H, W]` for 8x8, 30x12 and 30x30, returns `policy_logits` `[B, H*W]`, a value `[B, 6]` that sums to 1, and a score-margin output `[B, 5]`; (2) Green: residual trunk and the three heads (starting size 6 blocks x 32 channels); (3) Refactor. Verify: the shape tests pass.

## 6. Spike 1: inference cost (no production code)

- [ ] 6.1 Export a random-weight network of the starting size to ONNX, then time one forward pass and a batch of 3 on 8x8, 15x15 and 30x30 with ONNX Runtime set to 1 thread, inside the backend image limited to 0.25 vCPU and 0.5 GiB, and measure the memory of one loaded model and of 10 (3 levels x 3 AIs plus the backup). If a 30x30 pass takes more than about 1 s, repeat with a smaller network. Verify: the numbers, the chosen network size and the maximum number of AIs per level that fits in memory are written into the design's Open Questions, which are then closed.

## 7. Self-play and training

- [ ] 7.1 Gumbel search: (1) Red: with a fake network of fixed outputs, test that the search's improved policy puts most weight on the move that completes a U, and that it runs with the configured number of simulations; (2) Green: Gumbel search over the tensor engine; (3) Refactor. Verify: the search tests pass with fixed seeds.
- [ ] 7.2 Self-play examples: (1) Red: test that a self-play game yields one example per move with the encoded position, the search policy, the final result per seat and the final score margin, and that augmentation produces the expected symmetric copies; (2) Green: the game generator and augmentation; (3) Refactor. Verify: the tests pass on an 8x8 game with a fixed seed.
- [ ] 7.3 Training step: (1) Red: test that a few training steps on a small fixed set of examples lower the combined policy, value and score-margin loss; (2) Green: the training step; (3) Refactor. Verify: the test passes on CPU in under a minute.
- [ ] 7.4 Save and resume: (1) Red: test that a run saved at iteration N and resumed gives exactly the same network, stored games, random states and curriculum stage as a run that never stopped, and that older checkpoints are kept; (2) Green: save and resume; (3) Refactor. Verify: the test passes.
- [ ] 7.5 Promotion gate: (1) Red: test that a candidate with 58% becomes the best and one with 52% does not, with sides and board sizes balanced in the match; (2) Green: the evaluation match and the gate; (3) Refactor. Verify: the tests pass with fake players of known strength.
- [ ] 7.6 Curriculum: (1) Red: test that stages widen the board-size range up to 30x30 while still mixing in smaller boards, and that checkpoints are tagged with the stage they were saved in; (2) Green: the curriculum schedule; (3) Refactor. Verify: the tests pass.
- [ ] 7.7 End-to-end smoke run: (1) Red: test that a few iterations on 8x8, starting from random weights, finish and leave a valid, resumable checkpoint; (2) Green: wire the loop; (3) Refactor. Verify: the test passes in CI time.

## 8. Spike 2 and the Kaggle workflow

- [ ] 8.1 Spike 2 (no production code): measure self-play games per hour per size bucket on a Kaggle T4, and set the simulation count and the curriculum budget from it. Verify: the numbers and the settings are recorded in the design.
- [ ] 8.2 Kaggle workflow: (1) Red: test that the run entry point accepts a previous output folder and resumes from it, and starts fresh without one; (2) Green: the entry point; (3) Refactor. Write `training/README.md` with the local and Kaggle steps (create a private notebook, attach the previous output, run, download checkpoints). Verify: the test passes, and a Kaggle session resumes a run following the README alone.

## 9. Elo ladder and levels

- [ ] 9.1 Elo ratings: (1) Red: test that ratings computed from known match results come out in the right order, with the random player fixed at 0, separately per size bucket; (2) Green: the rating computation; (3) Refactor. Verify: the tests pass.
- [ ] 9.2 Ladder runner: (1) Red: test that each ladder player picks its moves with the level settings it is tried with (opening temperature, band, temperature, random symmetry), using the shared sampling fixtures; (2) Green: the round-robin runner and its report; (3) Refactor. Verify: a small ladder over the random player and two checkpoints produces a report with ratings for all three buckets.
- [ ] 9.3 Level table: (1) Red: test that only checkpoints from after the final curriculum stage are candidates; that level ranges do not overlap; that every AI of a level is rated inside its range in every bucket, so every Hard AI is above every Medium AI and every Medium AI above every Easy AI; that a candidate outside the range on any bucket is left out; that a level keeps at most the configured number of AIs, preferring candidates far apart in training; that no model belongs to two levels; and that the table lists, for each level, its AIs with a model file and per-bucket settings, plus the backup; (2) Green: level selection and the level table file; (3) Refactor. Verify: the tests pass with fake ratings.

## 10. Export

- [ ] 10.1 ONNX export and manifest: (1) Red: test that an exported model has the input `board` with dynamic `B`, `H`, `W`, the outputs `policy_logits` and `value`, no score-margin output, matches the PyTorch model on check positions within tolerance, and has a manifest with every field of `ai-model-format`; (2) Green: the export; (3) Refactor. Verify: the tests pass, and the exported file loads in ONNX Runtime.
- [ ] 10.2 Rejected export: (1) Red: test that an export whose outputs differ beyond the tolerance is rejected and leaves no model file; (2) Green: the check; (3) Refactor. Verify: the test passes.
- [ ] 10.3 Tiny test model: (1) Red: test that the export script can produce a tiny random-weight model with a valid manifest; (2) Green: the option; (3) Refactor. Verify: the file is produced, and it is handed to `add-play-vs-ai` as its test fixture.
- [ ] 10.4 Model README: (1) Red: test that every export writes `<model>.README.md` with the sections Overview, Architecture, Input, Outputs, Design decisions, Training, Evaluation, Limitations, Usage and Versioning; that its parameter count equals the exported network's; that its plane list, output shapes, Elo ratings, checkpoint id, training commit and `formatVersion` equal the manifest's; and that an export with a missing or mismatched README is rejected and leaves no model file; (2) Green: the README template and its generation at export; (3) Refactor. Verify: the tests pass, and the README of the tiny test model (10.3) reads correctly.

## 11. Training run and handover

- [ ] 11.1 Full training run (no production code): run the curriculum on Kaggle and the laptop until the largest boards stop improving, then run the ladder and produce the level table. Verify: every level has at least one AI, every AI is inside its level's range in every bucket, and each level beats the random player clearly.
- [ ] 11.2 Handover: export every AI of Easy, Medium and Hard and the backup model with their manifests and READMEs, the level table and the ladder report. Verify: every file passes the export checks, and the set is ready for `add-play-vs-ai`.

## Workflow follow-up

- Archive the change after review, once the models are handed over.
