# Owner café release procedure

The Owner café expansion is live and verified at application SHA `e43f9400ee83c585dda46d58147cea943bf82d27`. This runbook records the controlled rollout and its recovery steps.

## 1. Freeze and capture the recovery point

1. Record the exact currently live Render SHA and its settings. Confirm Render Auto-Deploy, Blueprint Auto Sync, and Supabase production deployments are off and all queues are clear. Keep the existing `bash build.sh`, start command, `/healthz/`, `DJANGO_DEBUG=0` and dedicated runtime connection.
2. Use the previously verified maintenance bridge on the **currently deployed, pre-0004 application SHA**. Set `DJANGO_MAINTENANCE_MODE=1` with **Save only**, then deploy that same SHA only after separate rollout approval. Verify health HTTP 200 and a representative application POST returning HTTP 503 with `Retry-After` and `Cache-Control: no-store`. Confirm the preceding generation has drained, there are no other application or automation writers and no relevant transactions are open. Keep the gate closed through backup, migration and grants.
3. With the approved VeraCrypt volume mounted, reuse the verified post-drain PowerShell backup procedure with `V:\Step851B`, `D:/Downloads/prod-ca-2021.crt`, the project’s administrative Session pooler on 5432 and a hidden password prompt. Use a fresh copy of the local `batch2-backup.ps1` and add these three entries to its `$tables` array before running it. The script retains the original application and Django support tables and excludes session data.

   ```powershell
   'public.checkins_menuitem'
   'public.checkins_review'
   'public.checkins_favorite'
   ```

   `checkins_cafehour` does not exist at this recovery point. Validate nonzero size, SHA-256 and `pg_restore --list`, including all three normalized tables, their two owned sequences and the historical tables. Restore with `pg_restore --exit-on-error --no-owner --no-privileges` into the existing disposable loopback PostgreSQL procedure on the encrypted volume. Verify migration history ends at 0003, constraints and sequences, and reconciliation reports zero drift on the isolated restore. Reconstruct needed local grants separately. Retain the encrypted recovery archive for the approved period of up to 30 days. Stop if verification fails.

## 2. Verify the target and apply only 0004

Use only the project’s verified **Session** pooler endpoint and approved administrator login `postgres.<project-ref>` at port 5432. Continue only if the owner explicitly accepts the documented pooler-to-database TLS limitation for this release. Client TLS must use `sslmode=verify-full` and the verified CA. Compare the project hostname and suffix privately with the Supabase Connect panel and the existing verification record. Confirm that `current_database()`, `session_user`, and `current_user` are all `postgres`. An unchanging backend PID and one atomic transaction are required. Django does not require a session advisory lock for this migration, and the operational freeze must exclude other migrators.

In a private PowerShell window in the reviewed release checkout, run the following commands after the backup restore and writer drain pass. PowerShell passes credentials only through Python’s private prompt and in-memory Django settings. Set the approved full main SHA when prompted. Keep the maintenance gate closed for any error.

```powershell
python tools/owner_cafe_migrate.py
```

The helper checks the sole planned operation is `checkins.0004_owner_cafe_catalog`, then applies it with the equivalent of `python manage.py migrate checkins 0004_owner_cafe_catalog --noinput`. It verifies the resulting plan is empty and runs read-only `reconcile_visits --expect-backend postgresql`. Migration 0004 has no coordinate fields. Its database defaults preserve existing café visibility and leave both historical and old-application drink inserts unlisted. The prior normalized application remains schema-compatible.

## 3. Apply and verify scoped runtime privileges

In a fresh private PowerShell window, run from the release checkout.

```powershell
$pooler = (Read-Host 'Verified production Session pooler hostname').Trim()
$login = (Read-Host 'Verified production administrative pooler login').Trim()
if ($pooler -cnotmatch '^[a-z0-9-]+\.pooler\.supabase\.com$' -or $login -cnotmatch '^postgres\.[a-z0-9]+$') {
    throw 'Expected the verified project Session pooler and administrative login'
}
Get-ChildItem Env:PG* | Remove-Item
$conn = "host=$pooler port=5432 dbname=postgres user=$login sslmode=verify-full sslrootcert=D:/Downloads/prod-ca-2021.crt connect_timeout=8"
& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' -X -W "--dbname=$conn"
```

Verify client TLS privately with `\conninfo`. Check that all three values in `SELECT current_database(), session_user, current_user;` are `postgres` before loading the grants.

```sql
\set expected_database postgres
\i tools/owner_cafe_runtime_grants.sql
```

The [SQL file](../tools/owner_cafe_runtime_grants.sql) validates migration history, owned sequence names, the runtime role and existing effective permissions. It aborts if Supabase API roles have unexpected access to the schedule objects. Investigate project default ACLs and arrange separate approval for any object-level remediation before continuing.

| Object | Added privileges |
|---|---|
| `public.checkins_cafe` | INSERT, UPDATE only on listing name, description, address, city, price range, contacts and visibility flags |
| `public.checkins_cafehour` | SELECT, INSERT, UPDATE only on opening and closing times |
| `public.checkins_menuitem` | UPDATE only on description, price and status |
| `public.checkins_cafe_id_seq`, `public.checkins_cafehour_id_seq` | USAGE |

Existing restricted grants remain in place. Runtime cannot reassign existing café owners, overwrite historical drink identities, or delete cafés, hours or menu rows. Before deployment, connect privately with the dedicated runtime login, confirm the effective grant matrix with `has_table_privilege`, `has_column_privilege` and `has_sequence_privilege`, and verify a read-only `LIMIT 0` query against each of the three tables. Supabase Storage requires no configuration.

## 4. Deploy and verify

Only after migration and grants pass and the owner approves deployment, open Render → MatchaTrail → **Environment**. Set `DJANGO_MAINTENANCE_MODE=0` using **Save only** and keep the dedicated runtime connection and `DJANGO_DEBUG=0`. On **Deploys**, use **Manual Deploy → Deploy a specific commit**, enter the approved full SHA from `main` and click **Deploy Commit**. Confirm that exact SHA is live, `/healthz/` and `/login/` return 200, and Auto-Deploy remains off.

Use exclusively designated synthetic records for the first hosted checks. Verify an Owner draft, hours and menu, publish it, find it in Explorer search, create a listed or manual visit and verify the Owner analytics and guestbook. Remove only the test visit and archive the test café. Verify final read-only reconciliation.

## Recovery and rollback

- If the migration errors or the connection drops, keep the gate closed. In a new verified administrative session inspect `public.django_migrations` and the schema before attempting anything else. Verify whether 0004 and its DDL committed. A failed grants transaction can be corrected and retried after checking state. Never fake migration history.
- If the new application fails, restore the previous recorded normalized application deploy with the writer gate closed. Keep the additive 0004 schema and the backup. The old application can serve the normalized baseline, but does not interpret the new availability metadata. Review visibility and data written by the new release before reopening or revoking any grants.
- Reverse 0004 only under a separate recovery decision after proving no new catalogue or schedule data needs preservation. Restore the verified backup to an isolated database first. Restoring over production would replace subsequent writes and requires explicit approval and a recovery plan.

## Verification record

The local Chromium run covered published discovery, hours copy and overnight/closed days, listed and manual drinks, historical editing, role navigation and Owner analytics. Local reconciliation found zero drift. The full SQLite suite passed 109 of 110 tests. The single failure, `test_whitenoise_serves_collected_static_files`, reproduces on the pre-feature Passport baseline and asserts middleware ordering. The expansion leaves the production settings and middleware order unchanged.

Disposable PostgreSQL 18 upgraded a populated 0003 fixture through 0004. Hashes of the existing café, menu, visit and review data matched across the upgrade after excluding the new columns. The previous Passport checkout successfully wrote a normalized visit under the prior runtime grants, and its drink identity defaulted to unlisted. The updated grants passed the Owner and Explorer workflow under the restricted runtime role. The database reported no pending migrations and zero drift.

The first 0004 attempt rolled back at the API access guard. Before committing the corrected migration, the operator revoked API-role privileges on only the new schedule table and its sequence, in the migration transaction. Global default ACLs and unrelated database privileges stayed unchanged. The three sequence advances from the aborted attempt were reproduced locally and retained.

## Production release verification

| Check | Result |
| --- | --- |
| Public HTTPS health and login | HTTP 200 on both routes |
| Login stylesheet, JavaScript and SVG | HTTP 200 with expected media types |
| Missing URL | HTTP 404 with the custom “A destination off the trail” message |
| GET /logout/ | HTTP 405 with `Allow: POST, OPTIONS`, consistent with the CSRF-protected POST form |

## Authenticated checks and reconciliation

All 13 authenticated hosted Playwright checks passed, covering Owner and Explorer login, Owner route isolation, draft visibility, weekly hours, menu pricing, publishing, Explorer search and menu browsing, both drink modes, Passport tickets and stamps, Owner feedback, cleanup and both POST logouts.

The final run removed synthetic visit ticket 108, returned the Owner visitor count to baseline and archived synthetic café 30. The earlier passing run archived café 29. Both archived cafés are hidden from Explorer discovery. Verified client TLS 1.3 and final read-only reconciliation reported zero drift.

## Release sign-off

Production migration 0004 and the reviewed runtime grants committed, the pending migration plan was empty, and the effective-access guard passed. Existing record fingerprints matched across migration. Isolated restoration verified the encrypted pre-0004 recovery archive. The application release is deployed and verified.

## Known optional contact field issue

The optional public contact inputs can display Django's `DatabaseDefault` sentinel because the unsaved draft instance uses database defaults without initializing those fields in Python. The email value can block browser validation. Clearing the inputs allows submission. A future form-only correction should set empty strings on new draft instances while preserving saved values on edit and the database defaults. No application fix was applied.
