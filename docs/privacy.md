# Photo and location privacy

- Evaluate on real photos with a documented source, author, and reuse licence. Use PublicStuff
  attachments only if permission for both bulk access and reuse is verified.
- Limit the preview taxonomy to six to eight Philadelphia non-emergency issue categories.
- Process uploads for the requested classification and discard the image afterward. Keep exact
  user coordinates out of storage, logs, and analytics. A ZIP is enough for history.
- Store raw photos, 311 extracts, database dumps, and checkpoints in private project storage.
  Use only ZIP or block-level information in the project’s photo labels and public examples.
- Before releasing a demo photo, strip metadata including EXIF GPS, blur readable plates and
  recognisable faces, verify the licence, and publish the required attribution.
- Obtain separate opt-in permission before retaining a contributed photo for future evaluation or
  training. Store contributor contact details separately from the image manifest.
- Send residents to the city’s official service pages. Residents enter their report details and
  complete their submission through Philly311.

## Completed public baseline checks

The Stage 4 input manifest records source, credit, licence, label evidence, and
privacy review for 66 admitted files. The hosted run used metadata-free
derivatives and masked identifying regions in four files. Its encrypted
artifacts and the final manifest matched their hashes on the SSK. [Stage 4 results](measurements/eval-zero-shot-2026-12-04.md)

## API upload checks

Stage 7 bounds the multipart body and holds the raw upload in memory. Tests
verified that EXIF orientation survives as pixels, GPS EXIF and PNG text are
removed, and files larger than the multipart library's usual spool threshold
stay in memory. Classification logs include a random request ID, ranked
scores, model version, and timing. The local API launcher omits request URLs
and client addresses from access logs. [API contract](api.md)

## Field, demo, and pilot checklist

Keep the open items for the specific contributed and public-facing copies
when they exist.

- [x] Blank project templates omit full street addresses and contributor contact fields.
  Photo IDs and scene IDs are opaque. Use only a ZIP and a block label when available.
- [x] Raw photos, private labels, scene groups, consent records, and split bundles are
  assigned private SSK storage. Run real image preparation on approved off-Mac compute.
- [x] For each Stage 8 demo image, record the source, rights for the intended use,
  applicable attribution, and privacy decision (`frontend/src/demo-data.json` and
  `frontend/src/components/Footer.tsx`). A public source's required author credit
  belongs in its provenance and attribution record. Private contributors use an alias
  or first name in the label sheet.
- [x] Inspect the full Stage 8 demo images, including backgrounds and reflections, for
  faces, readable plates, numbers on homes, and identifying documents. Redact salient
  details on a derivative (`PUB-42015` plate masked). Retain the photo only when the
  redacted copy still supports its label.
- [x] Export clean Stage 8 demo derivatives with metadata omitted and check the actual
  files (`ml.photo_privacy.checked_jpeg` verified all six files in
  `frontend/public/demo-photos/` have no EXIF, GPS, comments, or embedded thumbnails).
- [x] Record face/plate redaction and metadata checks for the six Stage 8 demo
  derivatives (`docs/measurements/frontend-stage8-2026-12-05.md`; pending Ismam's final
  deployment sign-off). Keep the same verification steps open for any future Stage 11
  field or pilot contributions.
- [ ] During Stage 11, obtain and record opt-in consent before retaining a contribution.
  Keep consent records and contact information in the separate private pilot file.
- [ ] If a photo becomes unusable or loses clearance, remove it from usable datasets
  and public demo surfaces, record the reason and date, and update the measurement
  denominator. For the locked test manifest, record a private exclusion without
  replacing the example. If already published, review all released copies that
  require correction.

[Labelling and ambiguity guide](../ml/LABELLING.md) · [Public-source review](../ml/PUBLIC_PHOTOS.md)
