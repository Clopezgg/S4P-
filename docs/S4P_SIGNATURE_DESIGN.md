# S4P SIGNATURE — owner-approved visual direction (2026-12-07)
Reference: combined image of project dossier, contract list, timeline, payment table, related-record inspector. White/ivory, graphite, jade; no fabricated imagery, balances, documents or statuses. Retain original theme ID for existing preferences.
## Acceptance
- [x] Initial implementation: warm-light theme, desktop header, permission-filtered workspace rail and existing navigation, search action, real project summary, independent physical and financial progress, milestones, contract allocations, documents and related-record panel.
- [ ] Complete exact reference layout across all modules: contractor master/detail, receipt preview using real authorized PDF, construction timeline, treasury, assets, home, mobile.
- [ ] Verify dark theme and saved preferences, keyboard, visual snapshots at desktop/mobile, authenticated journeys, contrast, build and CI on exact SHA; no change to authorization or financial semantics.
- [ ] Verify production deployment only after existing release gates; no data seeding or destructive migration.
The document inspector in the initial implementation shows real document metadata and download only; it is not an inline PDF preview. Contract allocations are not unique payment counts. Other modules continue using existing components. No completion claim without evidence.

Second increment: master/detail contractual ledger retains invoice preparation, payment and bank-reference editing actions; selection uses actual contract and allocation identifiers. Corrected ApiDownload destructuring after CI TypeScript error. Inline receipt preview still requires an authorized exact voucher/evidence link; do not fabricate it.

Third increment: explicit authorized preview of stored PDF/raster evidence in project inspector, never render HTML/SVG/unknown types, revoke blob URLs on unmount, stable accessible search and rail labels, palette contrast regression. This does not certify browser PDF rendering nor link receipts not already tied to a real evidence record.

Fourth increment: shared presentation grammar for all modern modules using both stable S4P theme IDs; Signature Dark, semantic token aliases, accessible jade controls, tables, tabs, cards, financial typography, mobile touch targets, contextual RBAC navigation and executive home with work queue/financial inspector. Existing data queries and mutation controls unchanged. This is broad shared styling, not evidence that every screen has a bespoke dossier or that authenticated visual comparisons have passed. Explicit non-S4P theme preferences remain supported.

Fifth increment: reusable record inspector on fixed assets, equipment, supplier directory, purchase orders and documents; selects by authoritative identifier and active company, preserves all existing edit/payment/approval actions, and reuses the authorized preview component. No new business records or changes to accounting. Remaining: verify each view visually, extend other specialized flows (construction, treasury, property-specific dossiers) and release gates.

Sixth increment: treasury account inspector with masked references and native currency, material detail, WBS phase inspector with actual budget/cost/physical progress and no fabricated amounts, and date-derived construction schedule with unit regressions. Underlying operations remain unchanged. Completion still requires authenticated visual validation and publication; missing business modules cannot be counted as redesigned screens.

Seventh increment: moved project financial and physical progress above tabs (closer to approved master dossier), added explicit dossier access from operational project home, and separated the schedule model from React component exports to resolve CI react-refresh lint. No lint rules disabled. Existing project edit access remains in place.

Eighth increment: the approved Signature identity is also visible on the public sign-in screen, and the planning regression now checks the same task in the timeline and the table rather than assuming a unique text occurrence. Render static preview is not an authenticated ERP environment; production still needs gated deployment. Saved theme choices are not silently overwritten.
