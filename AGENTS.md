# FixMyBlock project instructions

## Storage and compute

Use the checkout at `/Volumes/SSK/FixMyBlock/repo` for project work. Verify that the external volume is mounted at `/Volumes/SSK` before writing project files. If the drive is unavailable, pause writes until it is mounted.

Keep the private handoff in the sibling `handoff/` directory. Store downloaded and parsed data in `data/`, model weights and checkpoints in `models/`, and training and evaluation artifacts in `runs/`, all beside the checkout on the SSK. Direct project tool caches and temporary files to the sibling `cache/` and `tmp/` directories. Keep project environments on the SSK as well.

Use separate compute for dataset processing and model training. The SSK is the authoritative storage for inputs and persisted outputs. The GitHub repository is the public home for code and publishable documentation, with raw data and model artifacts stored on the SSK.

## Commit target

The project target is 270 meaningful Git commits. Commit each coherent implementation, test, or documentation slice after its focused checks pass. Keep the history granular enough to review each change independently. Track progress against commits reachable from `main` once the history exists.
