# GitHub Actions reliability

The December 5, 2026 audit started with 77 recorded runs. There were 69
successes, six failures, and two cancellations. All 40 standard CI runs in
that baseline passed. The table records the failures that were visible when
the audit started, along with the repair or successful follow-up.

| Earlier run | Cause | Repair and verification |
| --- | --- | --- |
| [PostGIS 47465661071](https://github.com/iferdous/FixMyBlock-311/actions/runs/47465661071) | An assert expected the spatial index to win on a 25-row fixture. | Test index eligibility separately and check the real query plan on the restored database. |
| [PostGIS 47470693432](https://github.com/iferdous/FixMyBlock-311/actions/runs/47470693432) | The second connection lost the test password. | Open the writer with the original test DSN. [Fresh PostGIS run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47580141375) |
| [Photo candidates 47473736890](https://github.com/iferdous/FixMyBlock-311/actions/runs/47473736890) | Pillow's JPEG reader lacked the frame-count attribute the collector expected. | Treat static images as one frame when that attribute is absent. [Follow-up collection](https://github.com/iferdous/FixMyBlock-311/actions/runs/47569688238) |
| [Zero-shot 47475445484](https://github.com/iferdous/FixMyBlock-311/actions/runs/47475445484) | A re-downloaded image differed from its reviewed hash. | Require the exact review copies, recheck their rights and bytes, and stop before loading CLIP on a mismatch. [Verified repeat](https://github.com/iferdous/FixMyBlock-311/actions/runs/47580050914) |
| [API benchmark 47577579705](https://github.com/iferdous/FixMyBlock-311/actions/runs/47577579705) | GNU tar could not find the archive member by the supplied name. | Extract the exact `./history.dump` member. |
| [API benchmark 47577802694](https://github.com/iferdous/FixMyBlock-311/actions/runs/47577802694) | Restoring into the image's pre-initialized database collided with the `topology` schema. | Create an empty database from `template0` before restoring. [Full benchmark pass](https://github.com/iferdous/FixMyBlock-311/actions/runs/47579805592) |

The [cancelled history import](https://github.com/iferdous/FixMyBlock-311/actions/runs/47465535480)
had stopped during loading. The [next completed snapshot](https://github.com/iferdous/FixMyBlock-311/actions/runs/47465788562)
restored 426,261 cases. The [cancelled Stage 6 run](https://github.com/iferdous/FixMyBlock-311/actions/runs/47570932549)
hit an out-of-bounds redaction. The box was corrected and the new input check
verifies all masks and the split before any model setup. The latest audit
matched the archived split fingerprint without scoring its locked test.
[Stage 6 input validation](https://github.com/iferdous/FixMyBlock-311/actions/runs/47580053774)

## Dispatch with sealed SSK inputs

The macOS job in the original successful API benchmark required a retry after
its signed link expired. Workflows now take draft release asset IDs. The
transfer job requests the assets when it starts and checks for a binary age
header before staging the ciphertext. An audit run with read-only draft
access received 403. Only the isolated transfer job gets the permission
needed to read drafts. Model and benchmark jobs use read-only repository
permissions and decrypt the temporary, one-day Actions artifacts separately.
[Read-only access test](https://github.com/iferdous/FixMyBlock-311/actions/runs/47579641510) ·
[Verified transfer](https://github.com/iferdous/FixMyBlock-311/actions/runs/47579805592) ·
[GitHub release asset API](https://docs.github.com/en/rest/releases/assets#get-a-release-asset)

| Workflow | Inputs | Temporary decryption secret |
| --- | --- | --- |
| Stage 4 zero-shot | `review_asset` containing `stage4-review.json` and the exact images under `files/`, plus the public `recipient` | `FIXMYBLOCK_STAGE4_COPIES_KEY` |
| Stage 6 model study | `study_asset` containing the review, copies, sealed Stage 4 cohort, and optional training label confirmation, plus the public `recipient` | `FIXMYBLOCK_STAGE6_COPIES_KEY` |
| Stage 7 API benchmark | `demo_asset` for the encrypted JPEG and `history_asset` for the encrypted snapshot | `FIXMYBLOCK_STAGE7_TRANSFER_KEY` |

Use Stage 4 `smoke_only=true` to check the checkpoint on a synthetic tensor,
or Stage 6 `validate_only=true` to prepare and verify a cohort without running
inference. Keep the source bundles and private keys on the SSK. Delete the
temporary drafts and repository decryption secrets after verifying the
outputs. A rerun uses the original commit. Dispatch a new run from `main`
after a code fix. [GitHub rerun behavior](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
