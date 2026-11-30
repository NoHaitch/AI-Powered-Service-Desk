# Service catalog and request forms

The employee portal loads nine published service definitions from PostgreSQL. The reviewed import source is [services.json](../../backend/app/catalog/services.json). The imported service records retain their slugs, titles, categories, descriptions, service details, eligibility guidance, preparation lists, and processing estimates.

| Table | Responsibility |
| --- | --- |
| `catalog_services` | Service metadata, stable slug, and publication state. |
| `catalog_forms` | Immutable JSONB form definitions keyed by service slug and version. |

The importer compiles the reviewed definitions to JSON Schema Draft 2020-12. The supported fields are text, dates, choices, and multiline justification. Each field has a stable key and title. Definitions include validation limits, unconditional requirements, and conditional requirements. For example, choosing Temporary in the VPN form requires an end date. The `x-field-order` extension preserves presentation order in JSONB, and `x-widget` selects the multiline control.

## API

| Request | Result |
| --- | --- |
| `GET /api/v1/catalog` | Published service summaries and processing estimates. |
| `GET /api/v1/catalog/{slug}` | Full service details plus `form_version` and `form_schema`. |
| `POST /api/v1/service-requests` | Submit `service_slug`, `form_version`, `answers` keyed by field ID, and optional `attachment_ids`. Returns `201` with a REQ reference and the saved request. |
| `GET /api/v1/service-requests`, `GET /api/v1/service-requests/{id}` | Owner-only paginated list and saved details. Detail returns answers with labels from the submitted version. |
| `GET /api/v1/service-requests/{id}/attachments`, `GET /api/v1/service-requests/{id}/attachments/{attachment_id}` | Owner-only list and verified private download. |

All endpoints require a current session and applicable employee access. Mutations require the configured HTTPS origin and CSRF. Submission to an unknown or withdrawn service returns `404`. Stale versions return `409` and the page reloads the current form on request. Invalid answers or attachment claims return `422`. The supported schema subset validates required fields, allowed choices, text limits, and actual calendar dates on the server. Access outside requester scope returns `404`. An already submitted request remains readable if its catalog entry is withdrawn.

Submission assigns the separate fulfillment queue and writes the ticket, form-version link, validated answers, optional attachments, and restricted audit in one transaction. A failure rolls back those database changes and preserves valid staged files. Requests start at Submitted. The shared ticket summary and description are copied from the request subject and business justification in the same transaction. My Tickets shows them independently of incidents. Answers are retained for the ticket lifetime. Staff fulfillment and approvals follow their own roadmap scope. See the [employee intake decision](../decisions/0011-employee-service-request-intake.md).

## Import and migration

Apply Alembic through `0009_service_requests`. The migration preserves existing incidents and uses separate PostgreSQL sequences for REQ and INC references. Sequence gaps are expected. Use the same Compose project and environment for build, migration, and import.

```sh
docker compose build backend frontend
docker compose --profile tools run --rm migrate
docker compose --profile tools run --rm migrate python -m app.catalog.import_catalog
docker compose up -d --wait
```

The importer uses the migration role and runs in one transaction. It updates service metadata and appends a form version when the generated definition changes. Identical definitions produce zero new versions. The import preserves withdrawals and leaves absent services alone. Runtime privileges permit reads.

## Verification

Employee request intake passed 37 checks on each PostgreSQL migration path, 25 Python checks through the Nginx HTTPS suite, and seven Chromium journeys. The API tests covered CSRF, stale versions, invalid fields and dates, current ownership, withdrawn services, preserved historical answers, and rollback if the audit write fails. Chromium verified form reload with values and a staged file preserved, submission, the request reference, an identical downloaded file, and reopening the request from My Tickets. The rebuilt seeded development stack reached `0009_service_requests` and its sign-in, form, and tracking smoke check passed.

The fresh and baseline-upgrade PostgreSQL suites each passed 35 tests, including schema consistency, repeat import, form history, and runtime write denial. The isolated HTTPS suite passed 22 Python checks and six Chromium journeys against PostgreSQL and Redis. Catalog coverage includes anonymous and administrator denials, withdrawn and unknown services, and employee access to the VPN form with its conditional date field.

The seeded local Docker stack reached `0007_service_catalog`. Two repeat imports each created zero versions. Local HTTPS and Chromium verified employee sign-in, the nine-service catalog, and the VPN form.
