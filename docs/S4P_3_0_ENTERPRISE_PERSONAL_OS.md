# S4P 3.0 — Enterprise & Personal OS

Owner approved the integrated vision on 2026-12-07. Preserve all existing financial records, routes, and authorization; do not create invented assets, payments, or balances.

## Release sequence and acceptance gates
- [ ] P0 (#13): verify official database identity and continuity, latest encrypted backup restoration, production login and exact release SHA. Reconcile changes after the historical snapshot.
- [ ] Financial core: one authorized, idempotent posting per actual operation; explicit external unposted tracking; reversal, concurrency, multi-currency, third-party ownership and subledger/GL reconciliation.
- [ ] Executive UX: responsive permitted module directory, simple/professional modes, real KPIs, scope-separated commitments; browser accessibility and mobile tests.
- [ ] Contracts: independently track physical, operational, payment and settlement states; project/phase/payee/evidence linkage; receipt PDF with unique reference and balance; reconcile against existing book.
- [ ] Property: ownership and legal dossiers, acquisition versus market valuation, obligations, improvements and debt, no automatic capitalization without approved posting.
- [ ] Procurement: need → quote → order → receipt → inventory/consumption; commitments and actuals never double counted.
- [ ] Vehicles: reuse equipment model where appropriate; owner, mileage, maintenance, fuel, documents and real costs.
- [ ] Documents: private access, links to existing records, versioning, retention, scanning and approved extraction.
- [ ] Calendar: scoped alerts, consent/preferences, scheduled worker independent of web sleep, idempotency.
- [ ] Reporting: cash forecast 13 weeks and 12 months, separate currencies and fund owners, distinguish planned/committed/invoiced/paid.
- [ ] PWA: verify installation, accessible mobile workflows, no offline posting without safe reconciliation.
- [ ] AI: read-only by default, permissions enforced server-side, grounded references and explicit approval for writes. No fabricated data.
- [ ] Release: exact SHA CI and authenticated critical journeys, restore and rollback proof, production readiness and fresh backup. No certification based only on deployed status.

Existing issue #15 remains active; this document extends it. Work in independently tested, additive increments. Do not weaken security or bypass gates. The first directory uses real registered routes and permissions and is not a claim that the specialist modules are complete.
