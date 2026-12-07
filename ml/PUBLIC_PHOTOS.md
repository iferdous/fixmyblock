# Public photos for the zero-shot baseline

Stage 4 starts with a small, manually labelled internet-photo set. These file-page
and collection checks were made on December 4, 2026. They establish a sourcing path.
Individual photos earn eligibility after licence, label, integrity, and privacy review.

## Sources

| Source | Use | Qualification |
| --- | --- | --- |
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) | First choice for specific road defects, street lights, dumped material, and Philadelphia scenes | Review the individual file's own licence, original source, and attribution. Artwork and identifiable people can have additional rights considerations. |
| [Open Images V7](https://storage.googleapis.com/openimages/web/download_v7.html) | Selected photographs and controls when its object vocabulary helps | Take a small per-class subset. Check its original landing page and image licence. The class label assists discovery and the visible scene determines the civic label. |
| [COCO](https://github.com/cocodataset/cocodataset.github.io/blob/master/dataset/termsofuse.htm) | Optional controls such as ordinary cars and intact streets | Verify the individual image rights at its original source. The consortium's annotation licence applies to the annotations. |
| [RDD2022 catalog](https://api.figshare.com/v2/articles/21431547) | Potential pothole and road-crack follow-up | The Figshare API returned an empty licence field for this archive. The maintainers list CC BY-SA 4.0 for images in a general repository section. Match the licence to the exact RDD2022 subset before using it. [Maintainer documentation](https://github.com/sekilab/RoadDamageDetector#license) |
| [Unsplash](https://unsplash.com/terms) and [Pexels](https://www.pexels.com/terms-of-service/) | Hold for this benchmark | Unsplash's standard terms restrict ML dataset use. Pexels restricts unauthorized automated extraction for ML. Start with separately licensed sources where the intended use can be verified per item. |
| City PublicStuff attachments | Hold | Permission for bulk extraction and reuse has yet to be verified. |

Use source photographs from documented human capture. A photo-sharing listing alone
cannot establish permission, a diagnosis, or a ground-truth label. Avoid generative
images and scenes based solely on a search-engine thumbnail. Prefer CC0, verifiable
public-domain status, CC BY, or CC BY-SA as applicable to the exact use. Keep the
licence URL, required author credit, and any modifications. Apply applicable
share-alike terms to released adaptations. Recheck rights before adapting or publishing
an image, including underlying artwork where relevant.
[CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

## Where to start for each label

| ID | Discovery starting point | Specific check |
| --- | --- | --- |
| `pothole` | [Commons potholes](https://commons.wikimedia.org/wiki/Category:Potholes) | Keep context that establishes a roadway. Set aside cracks, utility cuts, and standing water with unknown cause. |
| `abandoned_vehicle` | [Commons abandoned automobiles](https://commons.wikimedia.org/wiki/Category:Abandoned_automobiles) | Check the setting and credible signs of abandonment. A single flat tyre is a useful ambiguous example. |
| `graffiti` | [Commons graffiti in Philadelphia](https://commons.wikimedia.org/wiki/Category:Graffiti_in_Philadelphia) | Inspect both photograph rights and artwork context. Set uncertain murals aside. |
| `illegal_dumping` | [Commons illegal dumping](https://commons.wikimedia.org/wiki/Category:Illegal_dumping) | Look for street or alley evidence. Mix material types and avoid relying on a single rubbish-pile landscape. |
| `streetlight` | [Commons damaged street lights](https://commons.wikimedia.org/wiki/Category:Damaged_street_lights) | The category has visible damage files. Find operating-context evidence for night outages separately and track their count. Several angles of one lamp are one scene. |
| `sidewalk` | [Commons damaged sidewalks](https://commons.wikimedia.org/wiki/Category:Damaged_sidewalks) | Retain walking-surface context and visible level change. Check repetition across albums and geographies. |

These links are discovery leads. Stage 4 records the exact asset, source author and
licence that survived review. A licence or label remains pending until the underlying
file is verified.

## Review and evaluate

1. Copy the [blank provenance template](public_photo_template.csv) to the SSK. Use
   `PUB-001` style IDs. Set `review_status` to `candidate`, `accepted`, or `excluded`.
   Record the landing URL, asset ID, credit, licence URL and check date, source scene,
   visible evidence, privacy decision, and hash of the reviewed copy. Keep the full
   manifest and images private on the SSK. Publish aggregate receipts and approved
   demo attribution as needed.
2. Aim for **60 clearly labelled baseline photos**, 10 per category, within the handoff
   range of 50–100. Seek multiple photographers, cities, lighting conditions, and
   viewpoints. Log source and category counts. Report the limits of internet imagery
   when summarizing performance in Philadelphia.
3. Maintain a distinct `challenge` pool for clearly unsupported scenes, such as
   normal parked cars, intact street lights, utility cuts, murals, and ordinary
   rubbish set-out. Keep ambiguous images in a separately tracked review queue.
   Report unsupported and ambiguous case behavior separately from labelled accuracy.
4. Assign `baseline`, `challenge`, an optional `dev`, or a `demo` pool before evaluation.
   Group crops, mirrors, burst shots, and photos of the same scene across all pools.
   Count independent scenes, so one large album cannot dominate an apparent class
   result. Reserve demo images separately from scored results.
5. Freeze the baseline manifest and prompt versions before scoring. Compare the
   single-prompt and ensemble specifications on the same locked baseline. If a result
   motivates a prompt change, use a distinct development set and preserve the original
   comparison. Keep the black-box public baseline separate from any later supervised
   train, validation, or locked test manifest.
6. Record any reviewer disagreement, low-coverage category, or exclusion reason
   before looking at the model predictions. Use the [label guide](LABELLING.md) and
   the [privacy checklist](../docs/privacy.md) for every retained photo.

## Validate the reviewed set

Use `wikimedia_commons`, `open_images_v7`, or `coco` for `source_collection`.
Use `unsupported` for accepted challenge controls and `scene-001` style IDs for
related views. Record `cleared` or `redacted` after privacy review. Use the exact
Creative Commons identifier and canonical HTTPS URL, such as `CC-BY-4.0` and its
licence URL. Follow the individual source's terms and keep evidence in the private
manifest.

```sh
python -m ml.public_manifest "$PUBLIC_MANIFEST" --images "$REVIEWED_IMAGE_DIRECTORY"
```

The command checks accepted provenance, duplicate files and assets, scene overlap,
and hashes of the reviewed image copies. It prints counts by status, pool, and
baseline category. It accepts a working manifest with candidates and exclusions.
Review the counts against the collection targets before freezing the Stage 4 set.
Manual review establishes rights, visual evidence, and privacy decisions.

Downloads, image processing, and model runs take place in later stages. Use approved
off-Mac compute for actual data preparation and store project datasets on the SSK.
