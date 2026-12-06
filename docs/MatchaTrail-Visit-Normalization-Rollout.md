# Step 8.2.4 production rollout notes

The legacy CheckIn fields remain authoritative for all views and forms. Migration 0003 fills the derived MenuItem and Review records and only updates the nullable menu link on existing check-ins. The application writes both representations in one transaction. Favorites remains unused.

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
