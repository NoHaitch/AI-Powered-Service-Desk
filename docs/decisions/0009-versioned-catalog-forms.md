# ADR 0009 — Versioned service catalog forms

**Status:** Accepted for employee catalog browsing and form delivery.

Store service metadata in PostgreSQL and serve the current form from a versioned JSONB definition. Use JSON Schema Draft 2020-12 with a small set of field types, titles, choices, constraints, and conditional requirements. Preserve field order with an explicit annotation because JSONB object keys have no presentation order.

Keep the reviewed initial catalog in Git and publish through an explicit import. Versioning allows future service requests to identify the exact definition shown when collecting answers. Moving form fields into separate relational tables would spread a definition across rows and require additional version joins to reproduce a form. The JSONB document keeps its requirements together while relational keys identify services and versions.

Submission policy, stale-version acceptance, and retention for collected answers remain in the service request milestone. See the [catalog contract](../architecture/service-catalog.md).
