# Project documentation

M0 product planning is complete and M1 is active. The [project README](../README.md) summarizes current scope. See the [frontend guide](../frontend/README.md) for application setup and the [backend guide](../backend/README.md) for FastAPI, Swagger, and verification.

See the [Git and release workflow](git-and-releases.md) for focused commits, GitHub promotion from a feature branch through `dev` and `main`, the local merge gate, and manual releases.

See the [project roadmap](roadmap.md) for milestone status, the prioritized feature checklist, release gates, and open scope decisions.

See the [accepted incident intake and L1 triage requirements](requirements/incident-intake-and-triage.md) for the first slice. The [incident lifecycle backend contract](architecture/incident-lifecycle.md) covers L1 self-assignment and resolution.

See the [local-first architecture](architecture/local-first.md) for Compose setup, HTTPS routing, and datastore boundaries.

See the [frontend decision](decisions/0002-react-vite-and-bun.md) for the selected UI stack and release build direction.

See the [frontend experience guide](architecture/frontend-experience.md) for the sitemap, layouts, roles, live flows, and implementation priorities.

See the [PostgreSQL integration design](architecture/postgresql-integration.md) for the selected driver, sessions, and transaction boundaries. See the [database schema](architecture/database-schema.md) for the implemented data dictionary, ER diagrams, migrations, seeding, and Redis conventions.

See the [observability architecture](architecture/observability.md) for instrumentation priorities, the audit boundary, and optional local collection.

See the [M0 authentication and incident design](architecture/m0-authentication-design.md) for the accepted API and data contracts, threat model, and evaluation plan.

See the [M1 authentication operations guide](architecture/m1-authentication.md) and [auth boundary ADR](decisions/0007-local-authentication-boundaries.md) for local ingress, key lifecycle, seed accounts, and verification.

See [application policies and configuration](policies-and-configuration.md) for policy status and runtime settings as they are defined.

See the [project roadmap](roadmap.md) for milestone status, the prioritized feature checklist, release gates, and open scope decisions.

As design work is approved, this index will link to the product requirements and ITSM policies, architecture and data/API contracts, security threat model, testing and AI evaluation strategy, and local setup and operations guides. Each document should identify whether it describes a proposal, an approved design, an implemented capability, an experiment, or a deprecated approach.

Record significant decisions under `docs/decisions/` as they arise. Use a stable identifier and title, status, date, context, decision, alternatives, rationale, trade-offs, consequences, and references. Keep superseded records accessible and link them to their replacements.

Publish commands, configuration, and demo instructions when they can be checked against the repository.

See the [content and storage architecture](architecture/content-storage.md) for the private attachment foundation and proposed catalog, knowledge, and retrieval designs.

See the [read-only knowledge base](architecture/knowledge-base.md) for the corpus import, article metadata, and API contract.

See the [service catalog and request form contract](architecture/service-catalog.md) for the reviewed import, employee submission, and tracking API. The [employee intake decision](decisions/0011-employee-service-request-intake.md) records the version, fulfillment queue, and retention policies.

See [profile photos](architecture/profile-photos.md) for account uploads, scoped ticket display, and the storage decision.

See [workspace statistics scope](decisions/0013-workspace-statistics-scope.md) for reviewer and administrator dashboards.
