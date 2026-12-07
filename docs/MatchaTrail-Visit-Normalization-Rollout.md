# Step 8.2.4 production rollout notes

Step 8.2.4 retained legacy reads. Step 8.2.5 switched display and analytics to normalized relationships with logged compatibility fallback. Migration 0003 fills the derived MenuItem and Review records and only updates the nullable menu link on existing check-ins. The application writes both representations in one transaction. Step 8.2.6 adds Explorer Favorites independently of visit normalization.

## Release order

1. Confirm the intended database, applied migrations, recent backup, and verified recovery. Rehearse with a populated copy. Check the migration lock and runtime before choosing a production window.
2. Pause check-in writes and demo/import jobs through an approved operational mechanism. Drain old Gunicorn processes and in-flight writes **before** the Render build reaches migration 0003. Render runs migrations from build.sh before the new process starts. Treat the old version as active until it is demonstrably drained. An older binary unaware of Review may fail to delete a backfilled check-in because its Django deletion collector does not include that relation.
3. Apply the additive schema and transactional backfill through the reviewed release. Start only the dual-write application revision. With external and legacy writers still stopped, run the checks below using the intended production backend.
4. Verify no drift, matching demo and legacy projections, and both role-specific smoke tests. Resume supported writes. Review drift again before planning any normalized read cutover. Defer schema cleanup to a separate release.

```sh
python manage.py reconcile_visits --expect-backend postgresql
# If the check reports drift after old writers are drained:
python manage.py reconcile_visits --expect-backend postgresql --apply
python manage.py reconcile_visits --expect-backend postgresql
```

The default reconciliation reports drift and exits nonzero if mismatches exist. Applying it locks the legacy visits as they are examined and copies from the authoritative legacy fields in one transaction. A menu key whose stored label differs from the exact expected label stops the transaction and requires investigation. Never rewrite historical labels to resolve a collision.

## Writer and rollback limits

Supported check-in creation and editing use the transactional service. Django deletion removes the dependent Review while retaining MenuItems. The showcase seed uses the same synchronization. There is no Django admin route or supported visit import in the reviewed application. Direct ORM create/save, bulk operations, SQL, and unupgraded processes can bypass synchronization. Keep such writers stopped or migrate them to the service before enabling writes. Do not assume the initial backfill catches writes that commit later.

Before a read cutover, legacy fields can continue serving reads while a compatible application rollback is prepared. Roll back only to a build that knows the Review relation if deletes will remain enabled. If a rollback build omits dual writes, suspend writes or reconcile again after the old writers drain. Reversing migration 0003 does not remove the derived rows, and reversing schema migration 0002 would remove them. Keep additive tables and current data during incident recovery unless a separately approved restore requires otherwise.

## Step 8.2.5 normalized read cutover (proposed production sequence)

1. Use the dual-write, legacy-read revision for the first deployment phase. Apply the earlier drain and migration sequence and verify that only compatible writers can submit check-ins. Keep the normalized-read revision out of production until reconciliation reports zero.
2. With legacy and external writers drained, run reconciliation against the intended database, repair only if drift is found, and rerun the read-only check. Verify the normalized and legacy demo fingerprints and the dashboard projections. Check at least one direct visit URL, an edited visit, and the caf?-filtered guestbook.
3. Deploy the normalized-read revision only after the preceding checks pass. No additional schema migration is introduced by this cutover. Writes remain dual, so the rollback target can be the verified Step 8.2.4 dual-write revision. Keep the legacy columns and both shared fixtures throughout the rollback window.
4. If normalized output diverges unexpectedly, return to the dual-write, legacy-read revision. Preserve the database and the additive migration history. Investigate and reconcile after confirming the authoritative legacy state and the current writers. Re-enable normalized reads only after the original gates pass again.

### Read matrix

| Surface | Source after cutover |
|---|---|
| Explorer recent journeys and overview | Caf?-scoped menu display label for the recent list. Visit and distinct-caf? counts still describe CheckIn rows. |
| Stamps, ticket links and pagination | Existing check-in ID, date, order and caf?. No rating, review or drink content is needed to render a stamp. |
| Visit tickets and deletion confirmation | Caf?-scoped menu display label and normalized Review values where shown. |
| Check-in edit | Initial GET fields come from the menu and Review. Submitted values continue through the existing form, validation and transactional dual-write service. |
| Owner ledger and caf? filter | Unchanged owner-scoped visit queryset. Rows display menu labels and Review ratings/notes. The filtered average uses Review ratings. |
| Owner dashboard and per-caf? analytics | Review ratings drive overall/per-caf? averages and the five rating buckets. Group recorded drinks by their resolved menu display label within each caf? to retain exact historical grouping. Latest visit, ordering, total visits and distinct visitors continue to use visits. |
| Recent visitor feedback | Top three by the existing visit ordering. Eligibility and projected text use Review notes. Blank Review notes suppress stale legacy notes. |
| Demo verification and admin | Compare the legacy fields and normalized relations separately. Showcase seeding still dual writes. No admin interface exists. |

The compatibility path uses the legacy value only when a required normalized row is missing, or when a menu link points outside the visit's caf?. Cross-caf? menu labels are never displayed. Where related records are present and correctly scoped, those values are authoritative. A missing, invalidly scoped or disagreeing visit produces a count-only server warning. Treat warnings as an operational check failure and inspect them with reconcile_visits, which also checks SHA-256 identity consistency. Neither browser reads nor the fallback mutate data.
