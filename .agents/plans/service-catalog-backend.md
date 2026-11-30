# Backend service catalog

Move the nine existing service definitions to the backend while preserving their slugs, detail copy, processing estimates, and form behavior. Implement read-only API access for employees and render server-defined forms in the portal.

Store service metadata separately from versioned JSON Schema definitions. Compile the reviewed JSON source into the supported Draft 2020-12 field subset and import it transactionally. Keep answer submission, retention, ticket creation, and fulfillment at their existing milestone.

Verify both migration paths, repeat import, append-only form history, runtime grants, denied and unpublished API reads, and dynamic conditional controls in Chromium. Apply the verified build to the local seeded stack. See [catalog architecture](../../docs/architecture/service-catalog.md).
