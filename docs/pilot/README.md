# Stage 11 pilot runbook (10–20 Philly users, 2 weeks)

This folder prepares the operational templates and protocol for the Stage 11 pilot.
The live pilot runs on the deployed web URL (Stage 12) using the Stage 4/6 zero-shot
model and committed demo set; Stage 5 field photo collection remains deferred and optional.

## 1. Recruiting & consent (1 week before start)

- **Participants:** 10 minimum, 20 maximum Philly contacts (family in Upper Darby / West
  Philly, friends, Heights Philadelphia alumni/contacts, classmates). Do not recruit
  strangers off the street in v1.
- **Invite & consent message (copy-pasteable):**
  > FixMyBlock is a student project. Photograph a problem on your block (or try one of
  > the 6 demo photos) and tell me if it picked the right Philly 311 category — it takes
  > 2 minutes. It does **not** file anything to 311, does **not** store your photos
  > unless you say yes, and does **not** store your location. Your feedback (which
  > category it picked and whether it was right) is recorded anonymously.
- **Never promise the city will fix anything.** FixMyBlock routes and links out; the
  resident chooses whether to submit on Philadelphia's official form.
- Keep the invite-to-anonymous-ID mapping (`P01`–`P20`) in `docs/pilot/invite-list.md`
  (gitignored; never commit participant names or contact info).

## 2. Two-week execution protocol

- **Week 1 (guided):** Watch 3–5 users try the demo in person or on a call without
  helping mid-task. Note every hesitation, then ask follow-up questions afterward.
- **Week 2 (unguided):** Remaining users try the demo independently. Check in once
  mid-week and once at the end.
- **Target floor:** `>= 20` total pilot uses (`10 users × 2 uses`). Report exact counts
  honestly even if fewer than 20 uses occur.
- **Mid-pilot version rule:** Do not deploy fixes mid-pilot without recording the exact
  date and commit SHA so Week 1 and Week 2 outcomes remain separated.

## 3. Triage & optional volunteered photos

- Copy [feedback-log-template.md](feedback-log-template.md) to gitignored
  `docs/pilot/feedback-log.md` (or enable `PILOT_LOG_PATH` on the backend to record
  anonymous JSONL events) and summarize counts with `python -m scripts.summarize_pilot`.
- **Optional opt-in photos:** Only if a participant volunteers a photo and confirms in
  writing (*"you can use this photo in the project"*), save it to gitignored
  `data/photos/volunteered/`, blur any plates/faces and strip EXIF with `ml.photo_privacy`,
  and tag it `pilot-volunteer P03`. Do **not** add volunteered pilot photos to the locked
  v1 test set.
- Summarize the completed pilot in `docs/pilot/report-<date>.md` using
  [report-template.md](report-template.md).
