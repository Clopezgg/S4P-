# S4P ERP — Corporate production acceptance (2026-11-03)

This file is a **release gate**, never an assertion that S4P is already certified.

## Authoritative environment
- GitHub: `Clopezgg/S4P-`, `main`.
- Production SPA + FastAPI: `https://s4p-erp-api.onrender.com`; automatic deployment remains **disabled**.
- Render PostgreSQL `s4p-postgres-staging` is the current source-of-truth until a verified cutover. Its free instance reports expiration **2026-11-27**.
- Supabase `klnfxzyccohplnzbdecy` hosts private evidence and encrypted backups. The `s4p` business schema is **not** a replicated production ERP database. Do not point the application to it until migrations, restore and reconciliation pass.
- The historical Nexora instance and S4P static preview are **not** production authorities.

## Added CI/CD controls
- `s4p-secret-scan.yml`: Gitleaks v3 on changes introduced by PRs and pushes (a separate full historical review remains necessary).
- `s4p-codeql.yml`: Python and TypeScript static analysis.
- `s4p-dependency-audit.yml`: npm and pip vulnerability checks.
- `s4p-browser-e2e.yml`: actual browser, PostgreSQL, authenticated critical journey, private Azurite test storage and screenshot/trace evidence on failures.
- `s4p-release-provenance.yml`: manually-run gate that **fails closed** until protected GitHub `production` environment variables `S4P_DB_CUTOVER_CERTIFIED=true`, `S4P_RESTORE_DRILL_CERTIFIED=true` and `S4P_FINANCE_E2E_CERTIFIED=true` are set only after independent evidence; then rejects deployed SHA mismatches and checks readiness and fresh offsite backups.
- These jobs complement, not replace, existing transactional CI, backup checks and production login certification.

## Dependency scan findings discovered 2026-11-03
- Python: upgrade the cryptography dependency floor to 48.0.1 (reported fix for the seven pip-audit advisories); do not close until the job is green.
- Frontend: initial audit found six high-severity alerts. The candidate lockfile has since been updated; the blocking high/critical audit passed. Remaining low/moderate findings require documented triage, while full backend + browser E2E remains a mandatory release gate.
- Test-only Azurite uses its built-in emulator development connection; no test account keys in the repository workflow.

## P0: No irreversible business operations until these have evidence

1. **Data migration and continuity:** obtain an isolated full `pg_dump` of the current Render PostgreSQL through a privileged internal/private route. Restore it into an isolated target; compare row counts, primary/foreign keys, Alembic head, authorization roles, document references and accounting sums. PostgreSQL 16 → 17 differences require a dry run. Never apply migrations to an unknown or empty production target. The hosted Render connector cannot query the database while external IP allowlist is empty; do not weaken the network ACL to work around this limitation. Choose secure CLI/SSH/internal transfer.
2. **Backup/restore:** decrypt a *real* offsite production backup in an isolated recovery environment using approved secrets without printing them. Run `pg_restore`, validate company/project/user counts, vouchers, posted journal lines and `SUM(debit)=SUM(credit)`, then start a disposable FastAPI pointing only to that restored database. Validate storage and document references separately.
3. **Login and session:** configure `S4P_SMOKE_EMAIL`/`S4P_SMOKE_PASSWORD` as protected GitHub production environment secrets for the existing `s4p-production-login.yml`; execute it, then check login/logout and identity isolation on a mobile Safari browser.
4. **Business critical journey:** in a dedicated QA company, create company → project → 13 residential WBS phases → budget → treasury account → correctly classified remittance → supplier → contract → installment schedule → invoice → approved payment → PDF receipt and supporting evidence → GL/reconciliation → reversal. Check persistence after restart. **Never seed financial demo data into a live company**.
5. **Security governance:** configure a `main` branch ruleset from GitHub settings: review before merge and require green S4P validation, browser E2E, CodeQL, Gitleaks, dependency audit and relevant financial workflows. The installed connector cannot enforce branch protection through its permission scope; a repo admin must apply it in GitHub Settings.
6. **Version / deployment:** only merge after CI green; deploy exact `main` SHA manually to Render and run `s4p-release-provenance.yml`. Verify rollback steps and retained data before enabling business users.
7. **Training & operational readiness:** approve company identity, fiscal settings, chart of accounts, banks, permissions, document numbering, contractual approval policy and immutable posting rules. Provide a short operator manual and financial exception handling.

## Acceptance criteria
- No expiring **primary** database, restore drill passed against **real** snapshot, and monitored backups with an approved recovery objective.
- GitHub PR and `main` CI all green for **exact** release SHA; Render serves that SHA.
- Production browser, auth, business flow, AP/AR/Treasury/GL and evidence test evidence attached to the release; isolated tenant/security tests passing.
- Corporate S4P branding visible and responsive in Safari/desktop; legacy technical identifiers only changed with a tested compatibility migration.
- A named operator approves go-live; financial operations never rely solely on an HTTP health check or a passing mocked test.

## Safe cleanup after certification
- Archive rather than delete historical Azure/Nexora artifacts that provide rollback/audit evidence.
- Replace legacy **public-facing** strings and user manuals; do not rename persisted cookie names, event topics or schema identifiers without compatibility tests.
- Retire the old Render `nexora-group` service and S4P static preview **after** confirming no users depend on them and preserving rollback capability.
- Remove redundant deployment paths only after the canonical Render + Supabase configuration is reproducible.

**Status (2026-11-03): NOT CERTIFIED — do not claim official go-live.**


## Production PostgreSQL parity tool (read-only)

After restoring the real Render backup to a **separate** PostgreSQL target,
run the following from a secured worker with private access to both servers:

```sh
export S4P_SOURCE_DATABASE_URL='<injected privately; use sslmode=require>'
export S4P_TARGET_DATABASE_URL='<injected privately; use sslmode=require>'
cd backend
python s4p_db_reconcile.py
```

The tool executes read-only transactions on **both** connections and refuses
equal source/target identities. It requires S4P's essential business tables,
compares **every row of every public table** using deterministic SHA-256
fingerprints (including all column values, not merely table counts), the
single Alembic head and critical financial totals, and rejects any unbalanced
posted or reversed accounting documents. It never prints connection strings
or financial records. A mismatch fails with exit code 1. It does not restore,
delete, migrate, change Render `DATABASE_URL` or enable users; the separate
supervised cutover remains an explicit operation after all checks pass.

**Security:** do not paste real DSNs into a GitHub action, shared file, chat,
a terminal recording, or any public log. Use a private secret injection
mechanism. This script does not bypass Render's closed IP allowlist.


## Fail-closed production database startup

The Render application container must not run schema migrations implicitly.
`Dockerfile.render` executes `alembic current --check-heads` before starting FastAPI.
The command reads the current database revision and fails closed when the database
is not at *every* expected head. It does **not** apply migrations, stamp revisions,
modify `DATABASE_URL`, or repair an incompatible database.

Any required schema migration is a separate, supervised release activity:
1. Obtain a verifiable recent production backup and test an isolated restoration.
2. Confirm the source/target database identity and exact released Git SHA.
3. Reconcile Alembic, foreign keys, accounting balances, users and documents.
4. Obtain written human approval and a tested rollback procedure before running
   `alembic upgrade head` against the explicitly approved target using a
   private, authenticated connection; never insert secrets in tickets or logs.
5. Re-run the read-only head check, then deploy and verify `/api/version`,
   `/api/readyz`, `/api/backupz`, access controls and financial QA.

An application startup aborted by the read-only check is **not** authorization
to migrate production automatically or open the database IP allowlist.


### Recovery drill when the source database is unavailable

Set `S4P_RELEASE_OPERATION=offsite` on the isolated Render recovery service and
deploy the reviewed commit there. Keep the existing protected backup and bridge
credentials in Render. The drill reads the latest completed offsite snapshot,
verifies the encrypted archive and restores it into a disposable loopback
PostgreSQL cluster. Check the `S4P_RECOVERY` result for the backup timestamp,
restored revision, integrity checks, upgrade to the current Alembic head,
rollback rehearsal and cluster cleanup.
The report leaves the source revision unset. Record the backup age and identify
any writes between the snapshot and the source outage before approving cutover.
Production preflight still requires a fresh backup from a reachable source.


### 2026-12-01 production recovery checkpoint

- Render PostgreSQL 16 reports billing suspension following its 2026-11-27
  expiry. The API startup log shows a connection failure resolving that
  instance. The external IP allowlist remains closed.
- Render recovery deploy `dep-dc7ilp8n74is73bbke3g` ran commit
  `db191b87fa43d908a83d438bea767f2fb1d68182` in offsite mode. It restored
  the real snapshot dated 2026-11-27 09:44:52 UTC to isolated PostgreSQL 17.
  The report recorded revision `9083ca4ebf44`, ERP tables, companies and
  identity present, validated foreign keys, and ledger balance. It recorded
  no posted documents or receipts in this snapshot.
- The historical rollback rehearsal preserved business rows, booted the
  pinned previous application and removed the temporary cluster. Source
  parity and any writes after the snapshot remain unverified.
- The owner elected to continue without a paid reactivation. The free
  Aiven candidate was powered on for evaluation. Production cutover,
  authenticated production smoke and fresh automatic backups remain open.

### No-cost Aiven recovery preflight

The scoped recovery service is `s4p-release-recovery-hle6` in Render
`My Workspace`. Its offsite drill restores and migrates a disposable
PostgreSQL 17 copy, restarts that cluster, then checks its Alembic revision,
row fingerprints, referential integrity and ledger again. It reports
`restartPersistenceVerified` only after a fresh database connection succeeds.

The Aiven preflight is read-only and accepts only the dedicated empty
`s4p_recovery` database on the explicitly configured Aiven host. Put
`S4P_AIVEN_RECOVERY_DATABASE_URL` with `sslmode=verify-full`,
`S4P_AIVEN_EXPECTED_HOST` and `S4P_AIVEN_CA_FILE` in the isolated recovery
configuration. When the certificate is a Render secret file, use its
mounted path such as `/etc/secrets/aiven-ca.pem`. From that environment run
`python scripts/pg16_to_aiven_pg17.py --check-recovery-target`. The offsite
drill also reports this check as `verified`, `configuration_required`
or `failed`. A successful preflight establishes connectivity to the empty
test database. Restoration into Aiven and the production release gate are
separate operations.

| Route | Decision |
| --- | --- |
| Render service API | Prefer single-key updates and one scoped secret file. The bulk endpoint replaces variables. This integration exposes variable merge on the recovery service but no secret-file or environment-group read/write. The destination credentials must come from an authorized source. |
| Existing Render protected configuration | Reuse the backup bridge references already used by the recovery service. Report the presence and usability of Aiven-specific configuration through the read-only in-service probe. |
| GitHub Actions or an isolated PostgreSQL process | Keep the real offsite restore inside Render and synthetic QA on isolated PostgreSQL. GitHub protected secrets can be consumed by a scoped workflow if provisioned. The secrets API exposes metadata to permitted callers, never secret values. |
| Hosted alternatives | Keep the existing free Aiven 17 service as first choice. The existing Supabase project retains private backup storage and has a free 500 MB PostgreSQL option subject to inactivity pause. Neon has a free 1 GB option with scale-to-zero and would add a new database provider and backup integration work. Both alternatives still need restricted credentials, verified TLS and approval before official infrastructure changes. |

Public references: [Render environment API](https://api-docs.render.com/reference/update-env-var),
[Render secret files](https://render.com/docs/configure-environment-variables),
[GitHub Actions secrets](https://docs.github.com/en/rest/actions/secrets),
[Aiven free PostgreSQL](https://aiven.io/docs/products/postgresql/concepts/pg-free-tier),
[Supabase pricing](https://supabase.com/pricing), [Neon pricing](https://neon.com/pricing).

Render application startup uses `alembic current --check-heads`.
Protected release approval and reconciliation remain mandatory for production.

### Transfer the certified offsite snapshot into isolated Aiven

Keep the encrypted archive and its manifest in the private backup bucket.
After the read-only TLS preflight succeeds, use the recovery service only
with `S4P_RELEASE_OPERATION=offsite-copy` and pin
`S4P_AIVEN_RECOVERY_SNAPSHOT=2026-11-27T09:44:52+00:00` to the certified
snapshot timestamp. Any change to the selected snapshot timestamp fails
before decryption or copy. Keep the usual `offsite` mode for read-only
rehearsals.

The worker restores and verifies a disposable PG17 copy first, rehearses
Alembic and rollback, and checks persistence on restart. It then migrates the
verified local copy to the repository head and compares the original rows again.
The transfer accepts only the configured Aiven host and the empty
`s4p_recovery` database with `verify-full`. The destination is checked again
within the same transaction that imports its schema and rows. A per-table
count and SHA-256 mismatch aborts that transaction. The transfer never uses
`defaultdb`, never cleans the destination, and never changes the application
connection. Check `aivenRecoveryCopyVerified` and `aivenRecoveryRevision` in
the sanitized recovery status. Return the recovery service to `offsite`
after the one-time copy.
