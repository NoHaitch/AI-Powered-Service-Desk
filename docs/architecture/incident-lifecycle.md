# Incident lifecycle backend

The existing employee intake and L1 triage flow continues with the approved [self-assignment and resolution policy](../decisions/0010-l1-incident-assignment-and-resolution.md). Incident IDs, references, queue, and assessed priority are stable throughout the lifecycle.

| Transition | Authorized actor | Required input |
| --- | --- | --- |
| Intake → New | Signed-in employee | Summary, description, optional prompt review flag |
| New → Triaged | Active agent in the incident's L1 queue | Impact and urgency, with optional expected revision for existing clients |
| Triaged → Assigned | Active agent in the incident's L1 queue | Expected revision. The server assigns the caller. |
| Assigned → Resolved | The assigned agent with current L1 access | Expected revision and a plain-text resolution summary of 1–4,000 characters after trimming |

Reassignment, closure, reopening, pending work, escalation, conversations, and SLA clocks remain outside this increment.

## API

| Request | Use |
| --- | --- |
| `GET /api/v1/queues/l1/incidents?status=triaged` | List assessed incidents available to claim. The default status is `new`. Other accepted values are `assigned` and `resolved`. Existing pagination and prompt-review filtering apply to all views. |
| `GET /api/v1/incidents/{id}` | Read incident details within the current owner or queue scope. |
| `POST /api/v1/incidents/{id}/claim` | Send `{"expected_revision": 2}`. |
| `POST /api/v1/incidents/{id}/resolve` | Send `{"expected_revision": 3, "summary": "Replaced the faulty dock and confirmed both monitors work."}`. |

Both mutations require the signed access cookie, exact same-origin request, and family-bound CSRF header. They return `200` with the updated staff view, including a new `revision`. Staff views include `assigned_to` (UUID). The requester detail includes `assignee_name`, `assigned_at`, `resolution_summary`, and `resolved_at`, each null until applicable. Neither audience receives account contact information or restricted audit records. Employee incident summaries continue to show the current status and assessed priority.

Missing authentication returns `401`. Missing queue permission, invalid CSRF, or an attempt by another L1 agent to resolve an assigned incident returns `403`. Missing or out-of-scope incidents return `404` for a caller who can access the L1 queue. Stale revisions and disallowed state transitions return `409`. Malformed bodies and unknown queue status filters return `422`. After a conflict or uncertain response, re-read the incident before deciding whether to retry.

## Persistence and security

Apply Alembic revision `0008_incident_lifecycle` through the [separate migration service](database-schema.md#migration-and-local-seed-workflow). It adds assignment and resolution fields to `incident_details`. Constraints retain the existing assessment, enforce a valid assignee foreign key, and require lifecycle timestamps in order. Earlier New and Triaged rows retain their status and assessment without a data rewrite. Downgrade is gated when assignment or resolution history exists.

Each write first checks the current agent role and queue membership, then conditionally advances the ticket revision while rechecking queue access. It writes the detail and a restricted `claimed` or `resolved` audit event in the same transaction. An audit failure rolls back both the ticket revision and incident detail. The audit records the actor and transition without copying resolution text. Treat resolution text as requester-visible plain text and keep it out of operational logs.

The browser continues to exercise the existing intake and triage workflow. Claim and resolve are backend-only in this increment.

## Verification

- `UV_NO_SYNC=1 bash backend/tests/run_m1_postgres.sh` passed 36 checks on each of two disposable PostgreSQL instances. The checks covered fresh migration, an upgrade with a populated pre-lifecycle incident, model consistency, lifecycle constraints, and downgrade refusal after recording an assignment.
- `DESK_AUTH_TEST_PORT=18446 PLAYWRIGHT_BROWSERS_PATH=/tmp/desk-playwright bash backend/tests/run_m1_auth_https.sh` passed 23 Python checks and six existing Chromium journeys with real PostgreSQL and Redis through Nginx. The new API flow verified employee visibility, peer and out-of-queue denials, CSRF, stale revisions, concurrent claims and resolutions, revoked queue access, and rollback when an audit insert fails.
- Backend Ruff lint and format checks, mypy, and `git diff --check` passed.
