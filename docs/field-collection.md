# Stage 5 field-photo collection

Stage 5 prepares the optional Philadelphia contributor dataset. As of December 5,
2026, the collection has no contributor files on the SSK. The public zero-shot
cohort from Stage 4 remains the baseline. The Stage 5 tooling has been exercised
with synthetic fixtures. A measured field receipt requires real photos and the
independent reviews below.

## Target and coverage

Collect **200 eligible photos** across the six frozen photo labels, with at
least **20 per label**. The product keeps the two context-only routes available
through resident input. See the [photo data plan](photo-data-plan.md). Three walks of 35 good
photos yield 105. Plan for 95 contributor photos or extra walks if fewer arrive.

| Label | Target |
| --- | ---: |
| Pothole repair | 34 |
| Abandoned vehicle | 33 |
| Graffiti removal | 33 |
| Illegal dumping | 34 |
| Street light outage | 33 |
| Dangerous sidewalk | 33 |

Choose a West Philly walk, a second Philadelphia neighborhood, and commercial
and residential settings. Use the private plan on the SSK to record ZIP and block
details. Photos from Upper Darby can be useful for a regional comparison. Record
them separately when measuring how the model handles issues inside Philadelphia.
[Philadelphia city limits](https://opendataphilly.org/datasets/city-limits/) ·
[Philadelphia 311](https://www.phila.gov/departments/philly311/) ·
[Upper Darby](https://www.upperdarby.org/)

Collect from public sidewalks in daylight. For actual outages, use a safe,
accompanied dusk walk and frame the dark fixture alongside a working one when
possible. Stage 4 mostly tested visibly damaged fixtures. Seek close and wider
views that establish the setting for potholes and sidewalk faults, and retain
context showing when vehicle debris is part of a dumping case. Record each
physical issue as one scene even if it appears in several frames.

Keep camera location tagging off and record the ZIP and block manually if known.
JPEG is the simplest capture format. On iPhone, Camera → Formats → Most
Compatible switches new photos to JPEG. The preparation command also accepts
still PNG and WebP files. [Apple capture formats](https://support.apple.com/en-au/116944) ·
[NIST data minimization](https://csrc.nist.gov/glossary/term/minimization)

## Private intake and image review

Use the private `data/photos/` directories on the SSK for originals, derivatives,
review files, and locked bundles. Process real images on approved private
off-Mac compute with access to project storage. The public GitHub Actions photo
workflows handle the licensed public cohort.

1. Use the [contributor handout](../ml/FIELD_PHOTO_HANDOUT.md) for requests. Record
   the photographer's express opt-in, date, and evidence privately. Permission
   for private evaluation and training leaves any public demo decision separate.
   Record the contributor as a short alias in the labels.
2. Fill the [label template](../ml/labelling_template.csv) and the
   [scene template](../ml/scene_groups_template.csv). Set ambiguous cases aside.
   Record only a ZIP and block-level street label when available. Keep all angles
   of an issue in one group, including photos from different contributors.
3. On the upright full-resolution preview, mark identifying areas as a JSON array
   of `[left, top, right, bottom]` pixel boxes. Prepare a new clean JPEG.
   Omit the `--redactions` argument when inspection finds no identifiers.

   ```sh
   python -m ml.photo_privacy "$ORIGINAL" "$CLEAN/FMB-001.jpg" --redactions "$BOXES"
   ```

   The command corrects orientation, masks the marked pixels, and creates a new
   JPEG from the pixels. It checks the metadata and returns its SHA-256. Open
   the finished copy and inspect backgrounds, reflections, faces, plates, and
   visible identifiers. Keep it only if the reviewed copy still supports the
   label. [Pillow orientation handling](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html#PIL.ImageOps.exif_transpose)

4. When permission and visual clearance are recorded, enter
   `private_eval_training`, the clean SHA-256, and `clear` in the
   [review template](../ml/field_photo_review_template.csv).
   Set the label row's `exif_stripped` to `yes` and `blur_needed` to `no`.
   The intake checks the files as well as those declarations.

## Agreement, spot checks, and lock

Run the following from the checkout. The worksheet directory and the final
bundle path are new private paths.

```sh
python -m ml.field_collection sample --manifest "$LABELS" --scene-groups "$SCENES" \
  --clean "$CLEAN" --review "$REVIEWS" --output "$WORKSHEETS"
```

Give another reviewer the 30 sampled clean photos, the blank `agreement.csv`
and the label guide with the primary answers withheld. The sample spans unique
scenes and balances categories when the collection permits. The second reviewer
can answer `ambiguous`. Ask them to look for the same evidence a resident
could provide. Separately, inspect the ten photos in `privacy.csv` and enter
`clear` only for the copies that pass visual inspection. The hashes tie both
worksheets to the actual images.

```sh
python -m ml.field_collection agreement --manifest "$LABELS" --scene-groups "$SCENES" \
  --clean "$CLEAN" --review "$REVIEWS" --agreement "$ANSWERS"
python -m ml.field_collection publish --manifest "$LABELS" --scene-groups "$SCENES" \
  --clean "$CLEAN" --review "$REVIEWS" --agreement "$ANSWERS" --privacy "$SPOT_CHECK" \
  --output "$BUNDLE"
python -m ml.field_collection verify "$BUNDLE" --clean "$CLEAN"
```

The minimum is **27 of 30 agreements**. Preserve the original result if it falls
short, review the disputed examples and label guide, and record the repeat as a
new check. Exact agreement describes this sample. The report pairs the rate with
per-category counts and a Wilson interval. [NIST interval method](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

A successful run locks every clean-file hash and all supervised split manifests.
The existing scene-disjoint splitter uses seed **42** and targets **140/30/30**
at 200 eligible photos. Its receipt flags a test split that falls below target
because groups must stay together. Publish only `photo-collection.json`, which
contains counts and summary measurements. Keep the full bundle in private
storage. [Grouped validation](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data)

Keep the Stage 4 evaluation photos and their other crops out of training and
development. If a photo loses permission, update the private intake, exclude
any locked test example through the split audit log, and make a new collection
version before further training.
