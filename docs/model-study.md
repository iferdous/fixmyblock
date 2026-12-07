# Stage 6 model study

Stage 6 uses an independent, licence-checked Wikimedia Commons cohort. Stage 5
Philadelphia field collection remains deferred. Stage 4's 60 supported photos
and six controls are sealed and provide the original baseline and the
historical performance check for any candidate that advances.

## Data and evaluation

A visual review required a visible civic issue, recorded the supporting
evidence, removed alternate views of reviewed scenes, and marked identifying
regions for redaction. The freezer checks the exact reviewed copies and current
source licences. The study verifies that source IDs, reviewed-copy SHA-256s,
and original-file SHA-1s are disjoint from Stage 4. Scene review covers
alternate viewpoints that exact hashes cannot detect. The private SSK archive
holds source records, review evidence, images, and the split lock.

The seed assigns five scenes per category to test, up to three per category to
validation, and reserves the remainder for training. Unsupported controls go
to validation and test. The workflow opens test images for inference after
recording the candidate and any selective-routing threshold. The same pinned
OpenCLIP checkpoint, prompt ensemble, label order, and ranking metrics from
Stage 4 make the comparisons directly interpretable.

1. The frozen baseline ranks the six supported labels. A training photo whose
   own-label score falls below 0.05 is flagged for visual review. The workflow
   stops before fitting if a flagged label lacks a recorded review.
2. The linear probe fits L2-regularized multinomial logistic regression to
   normalized frozen image embeddings using CPU PyTorch L-BFGS with C=1.
   Frozen embeddings are saved privately. A gain of at least five percentage
   points in validation Top-1 sends the probe to the locked test.
   [CLIP paper and linear-probe evaluation](https://proceedings.mlr.press/v139/radford21a.html)
3. The next rung adapts the final visual projection against the original text
   embeddings with a fixed temperature and a penalty for moving away from the
   pretrained projection. Training includes the original and two augmented
   variants per image and uses inverse-frequency class weights for the slight
   imbalance. It stops after three epochs without a validation gain, with a
   20-epoch cap. The augmentation keeps most of the frame and applies before
   standard CLIP preprocessing.
   [ProLIP paper](https://arxiv.org/abs/2410.05270)

A challenger needs a 10-point locked-test Top-1 gain, at least 85% locked-test
Top-3, and no more than a five-point Stage 4 Top-1 drop. With 30 supported
test photos, the Top-1 gate represents three extra correct rankings. Stage 4
and the independent cohort are curated public proxies for Philadelphia
resident uploads. Both have few controls, and some of the Commons scenes may
have appeared in foundation-model pretraining.

## Unsupported photos and score interpretation

The study compares the highest supported-label softmax score with a cosine
margin between the closest supported prompt and the closest intact or routine
scene prompt. On validation, a rule must cover at least half of the supported
photos, keep every covered supported prediction correct, and accept zero
unsupported controls. Among qualifying rules, the selection maximizes
supported coverage. The frozen rule is then scored on test. Resident review
remains mandatory for every suggestion.

The mean Top-1 match score minus Top-1 accuracy is a descriptive gap for this
cohort. Relative softmax scores depend on the supplied labels and have no
validated probability interpretation for residents. A few held-out controls
also leave substantial uncertainty about coverage on real submissions.
[Neural network calibration](https://proceedings.mlr.press/v70/guo17a.html) ·
[Selective classification](https://papers.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html) ·
[NINCO and out-of-distribution detection](https://arxiv.org/abs/2306.00826)

## Reproducibility

[The manual GitHub Actions workflow](../.github/workflows/model-study.yml)
verifies the checkpoint digest and runs inference and fitting on hosted Linux
CPU. It emits public aggregates and a separate age-encrypted archive of the
cohort, frozen embeddings, fitted checkpoints, and private diagnostics. To
reproduce a result, use the archived study
with its original manifest and split lock, the pinned checkpoint, and the
unchanged Stage 4 cohort. Keep those inputs and the new output directory on the
SSK. Compare the study fingerprint and the git revision with the receipt.
[December 5 training report](measurements/train-report-2026-12-05.md)

Use the hosted workflow's `validate_only` option to check the review,
redactions, and split without opening the test for inference.
[Sealed input instructions](actions.md#dispatch-with-sealed-ssk-inputs)
