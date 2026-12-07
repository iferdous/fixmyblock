# Photo labelling guide

Use the six IDs from [the photo taxonomy](categories.py). The ID describes a
possible Philly311 route based on the visible evidence and any documented context.
Label each image before seeing model output. For internet photos, cite the context
in the private provenance manifest and leave unverified location details blank.
[Photo data plan and route evidence](../docs/photo-data-plan.md)

## How to label a photo

1. Identify the issue and its setting. A road travel lane, a pedestrian walkway, and a
   property lot can look similar in a tight crop.
2. Use the examples below to check whether the visible evidence supports one category.
   Where the category depends on context, confirm it from a credible source note or a
   contributor who observed the issue. Record that evidence in a short note.
3. Mark a photo ambiguous when two issues are equally prominent, required context is
   missing, or two reviewers cannot agree. A clearly dominant issue can be labelled
   when the secondary issue would leave the correct route unchanged.
4. Aim for a sharp image with enough context to identify the setting. The issue should
   generally fill about a third of the frame for clear positives. Use dusk or night
   views when lamp operation is the evidence. Keep harder but reliably labelled
   viewpoints for evaluation, with their difficulty recorded before predictions.
5. Flag background faces, readable plates, identifying documents, and precise-location
   clues for review. The supervised split uses privacy-cleared images. See the
   [privacy checklist](../docs/privacy.md).

## Pothole Repair · `pothole`

An asphalt or paved-road surface has a visible cavity with missing material in the
area used by vehicles.

| Include | Exclude or hold for review |
| --- | --- |
| A round hole with broken asphalt edges in a travel lane | A long crack or wheel rut with the road surface still intact |
| An asphalt repair patch that has broken into an open cavity in the roadway | A square utility cut or a depression around a manhole with no missing asphalt |
| A shallow but clearly missing patch of asphalt in a marked parking lane | A missing slab on a pedestrian sidewalk, which may be `sidewalk` |

## Abandoned Vehicle · `abandoned_vehicle`

A street vehicle has visible evidence of sustained abandonment or credible context of
immobility together with physical evidence consistent with the city's route.

| Include | Exclude or hold for review |
| --- | --- |
| An immobilized curbside vehicle with several wheels or major parts missing | A dusty or older vehicle with otherwise ordinary parking |
| A car with multiple flat tyres and a credible report that it remained in place | A car temporarily parked with a single flat tyre |
| A stripped vehicle on a street verge with compelling visible signs of disuse | A vehicle in a scrapyard, museum, repair shop, or controlled storage area |

Use neutral wording when the image supports only a possible match. Philadelphia Police
make the official determination. [City criteria](https://www.phila.gov/2021-04-19-everything-you-need-to-know-about-abandoned-vehicles-in-philadelphia/)

## Graffiti Removal · `graffiti`

Markings consistent with unauthorized graffiti are visible on a permanent surface, with
enough evidence to distinguish them from commissioned artwork or signage.

| Include | Exclude or hold for review |
| --- | --- |
| A simple spray tag across a utility cabinet | A commissioned mural with contextual evidence of authorization |
| Repeated spray tags on a storefront shutter with a credible report of vandalism | A printed sign, poster, painted storefront logo, or temporary utility marking |
| A new painted tag over a street sign or an already painted wall | An elaborate painted piece with uncertain authorization |

## Illegal Dumping · `illegal_dumping`

A substantial deposit of discarded objects or material is left in a setting consistent
with unauthorized disposal after the dumping occurred.

| Include | Exclude or hold for review |
| --- | --- |
| A discarded sofa and broken furniture blocking an alley | Bags at a regular collection point while the pickup timing remains unknown |
| A pile of construction debris dumped beside a public sidewalk | Bagged materials staged for an authorized cleanup |
| Several discarded tyres left on the edge of a road or public lot | An overflowing municipal bin or scattered ordinary litter |

Photographing a pile gives evidence of its contents and placement. A known collection
site or uncertain disposal context can make the label ambiguous.

## Street Light Outage · `streetlight`

A street or pedestrian-area lamp shows convincing outage evidence in operating
conditions or visible damage to the fixture that would prevent lighting.

| Include | Exclude or hold for review |
| --- | --- |
| A dark lamp head at night beside operating lamps of the same style | An intact lamp in daylight with no operating evidence |
| A dark section with operating adjacent lamps and a credible local outage note | A dark silhouette in a poorly exposed frame with no comparison |
| A detached or visibly smashed street-light head on an otherwise stable pole | A traffic signal, private porch lamp, or scene with an active hazard |

## Dangerous Sidewalk · `sidewalk`

The pedestrian walkway has a visible raised edge, gap, or broken surface that creates a trip hazard.

| Include | Exclude or hold for review |
| --- | --- |
| A concrete slab visibly raised by tree roots | A hairline crack with the slabs still level |
| A missing paving section across a pedestrian path | A road-surface pothole in a traffic or parking lane |
| Broken pavers or a deep lip interrupting the sidewalk | Loose litter, staining, or a wet but intact walkway |

## Ambiguity and review

- Keep ambiguous inputs with `ambiguous=yes` in the private manifest. Preserve a provisional
  category if the evidence leans one way, or leave it blank when there's no defensible label.
  The split tool assigns these rows to the ambiguity file for separate error review.
- Record one reason for the judgement, such as `two co-dominant issues`, `authorization unclear`,
  or `schedule unknown`. A confident unsupported scene belongs in the separate Stage 4
  unsupported-image evaluation set.
- Use the same private scene group for all views of one issue, crops, and copies, including when
  they have different candidate labels. Set the group before any split assignment.
- In a future collection, have two people label a stratified sample of at least 30 photos
  independently and compute exact first-pass agreement before adjudication. Count
  disagreements and unresolved ambiguity. The handoff agreement target is 90 percent.
  Keep a record of any label clarification and date it before the evaluation is locked.

### Context-only civic routes

A user can enter text or choose the relevant civic route for missed collection or a vacant
lot. A photo of ordinary set-out containers needs the scheduled pickup time and confirmation
the truck missed them. A lot photo needs evidence of vacancy and a maintenance concern.
Treat either case as unsupported or ambiguous for the six-label photo benchmark as the
evidence warrants. [Six-label decision](../docs/photo-data-plan.md)

## Fill the supervised manifest

Copy the [blank manifest](labelling_template.csv) and [scene-group sheet](scene_groups_template.csv)
to private SSK storage. Use a sequential `FMB-001` style ID and the matching filename,
for example `FMB-001.jpg`. Use the stable category ID from this guide. Enter a first name
or single-word contributor alias. Enter a five-digit ZIP, a block label such as
`Woodland Ave, 1900 block`, and an ISO date when each is known. Keep notes brief and
leave personal details out of them.

Use `yes` or `no` for the three review fields. `blur_needed=yes` means identifying
content still needs work. Set it to `no` on the reviewed copy after privacy clearance.
`exif_stripped=yes` records checked metadata removal. Leave the `split` field empty
for the tool to assign. In the sidecar, use an opaque ID such as `scene-014` rather than
an address, uploader account, or descriptive landmark. Map every photo to exactly one
scene, including rows marked ambiguous.
