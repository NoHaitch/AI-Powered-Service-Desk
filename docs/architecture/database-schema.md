# Database schema

PostgreSQL owns durable state in the `desk` schema. M1 adds a minimal ticket root and an incident subtype. Identity, intake, audits, knowledge, and catalog are separate modules of the backend modular monolith. SQLAlchemy 2.x declarative models share a metadata registry. Alembic uses synchronous Psycopg 3 with the migration role. The FastAPI runtime uses async Psycopg 3. Pydantic API contracts are separate from persistence models. [M0 contract](m0-authentication-design.md#postgresql-data-contract) · [Shared ticket ADR](../decisions/0005-shared-ticket-identity.md)

## Implemented relationships

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : receives
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o{ QUEUE_MEMBERSHIPS : holds
    SUPPORT_QUEUES ||--o{ QUEUE_MEMBERSHIPS : scopes
    USERS ||--o{ TICKETS : requests
    USERS ||--o{ ATTACHMENT_OBJECTS : uploads
    TICKETS ||--o{ TICKET_ATTACHMENTS : owns
    ATTACHMENT_OBJECTS ||--o| TICKET_ATTACHMENTS : claims
    ATTACHMENT_OBJECTS ||--o{ ATTACHMENT_AUDIT_EVENTS : records
    SUPPORT_QUEUES ||--o{ TICKETS : receives
    TICKETS ||--o| INCIDENT_DETAILS : specializes
    USERS o|--o{ INCIDENT_DETAILS : assigned_to
    INCIDENT_DETAILS ||--o{ INCIDENT_AUDIT_EVENTS : records
    USERS ||--o{ INCIDENT_AUDIT_EVENTS : acts_in
    USERS ||--o{ REFRESH_FAMILIES : owns
    REFRESH_FAMILIES ||--o{ REFRESH_CREDENTIALS : rotates
    REFRESH_CREDENTIALS o|--o| REFRESH_CREDENTIALS : precedes
    USERS o|--o{ AUTH_AUDIT_EVENTS : acts_in
    REFRESH_FAMILIES o|--o{ AUTH_AUDIT_EVENTS : concerns
    CATALOG_SERVICES ||--o{ CATALOG_FORMS : versions
    CATALOG_FORMS ||--o{ SERVICE_REQUESTS : validates
    TICKETS ||--o| SERVICE_REQUESTS : specializes
    SERVICE_REQUESTS ||--o| SERVICE_REQUEST_SUBMISSIONS : audits
    AUTH_LIMITER_STATE {
        integer id PK
        uuid generation
        timestamptz recover_after
        timestamptz updated_at
    }
```

## Data dictionary

IDs are native UUIDs unless noted. Timestamps use `timestamptz`. Fields are non-null unless marked optional. Foreign keys use PostgreSQL's restrictive `NO ACTION` behavior. Memberships use composite primary keys.

| Table | Fields and integrity |
| --- | --- |
| `users` | `id`, unique normalized `email`, optional legacy `username` for administrative sign-in, `display_name`, deferred-on-load Argon2id `password_hash`, `created_at`, optional `disabled_at`. |
| `roles`, `user_roles` | Role UUID and unique `code` for employee, agent, or administrator. Grants link `user_id` and `role_id` with unique membership and an index for reverse lookup. |
| `support_queues`, `queue_memberships` | Queue UUID, unique `code`, `name`, integer `tier` constrained to L1 for incident queues and null for fulfillment. Memberships link `queue_id` and `user_id` and have a reverse lookup index. |
| `tickets` | UUID, `kind` selects the incident or service request subtype, unique immutable `reference`, `requester_id`, `queue_id`, trimmed `summary` (1–120 characters), trimmed `description` (1–4,000), positive `revision`, `created_at`, and `updated_at`. Composite indexes support requester history and oldest-first queue ordering with the UUID tie-break. |
| `incident_details` | `ticket_id` is both PK and FK. `status` is New, Triaged, Assigned, or Resolved, and `prompt_review` defaults to false. `impact`, `urgency`, numeric `priority` (1–4), and `triaged_at` are absent for New and required after triage. Assigned and Resolved require indexed `assigned_to` (user FK) and `assigned_at`. Resolved additionally requires `resolved_at` and a trimmed 1–4,000-character `resolution_summary`. Timestamps are ordered. A partial index supports open intake flag filtering. |
| `refresh_families` | UUID, indexed `user_id`, `authenticated_at`, `last_refreshed_at`, `idle_expires_at`, `absolute_expires_at`, and optional paired `revoked_at` and `revocation_reason`. Deadline ordering and revocation reasons are constrained. |
| `refresh_credentials` | UUID, `family_id`, unique 32-byte `digest`, `issued_at`, `expires_at`, optional `consumed_at` and `predecessor_id`. A same-family composite FK, one root, one successor per predecessor, and one unconsumed credential per family prevent branching and duplicate active credentials. A successor requires a consumed predecessor. Consumption cannot be reversed. |
| `incident_audit_events` | UUID, indexed `ticket_id` and `actor_id`, `request_id`, `occurred_at`, and typed action and transition fields. Submission, triage, claim, and resolution capture the actor and transition. Triage also captures the assessment. Retained for the life of the incident. |
| `auth_audit_events` | UUID, optional indexed `actor_id` and `family_id`, `request_id`, indexed `occurred_at`, and bounded `action` and `outcome`. Unknown-identity failures can omit user and family. Configurable retention defaults to 90 days. |
| `auth_limiter_state` | Singleton integer `id=1`, `generation` UUID, optional `recover_after`, and `updated_at`. Its durable state remains separate from Redis counters. The limiter uses it to fence counter generations and persist cooldowns. |
| `catalog_services` | Stable string `slug` as primary key, title, category, description, details, eligibility criteria, preparation array, processing estimate, and publication flag. |
| `catalog_forms` | Composite primary key of service slug (foreign key) and positive integer version, with the form definition stored as JSONB. |
| `service_requests` | Shared ticket UUID, composite foreign key to the submitted catalog version, validated JSONB answers, and Submitted status. |
| `service_request_submissions` | Restricted submission event with the request UUID, actor UUID, correlation ID, and server timestamp. |

### Transaction and access boundaries

- Ticket creation inserts the root, its incident detail, and the audit event in one transaction. The deferred reverse foreign key rejects an incomplete ticket at commit. PostgreSQL generates `INC-000001`- and `REQ-000001`-style references from separate sequences with at least six digits. The runtime cannot insert or edit the reference. Gaps are expected.
- Triage, claim, and resolution check the agent's current role and queue membership. Resolution also requires the current assignee. A revision-guarded ticket update claims the write before its detail and audit changes. Every root update advances the revision by one. A failed audit insert rolls the transaction back. The domain evaluates the impact and urgency matrix. Queue tier comes from `support_queues` and remains independent of priority.
- Refresh and logout lock the family row and revalidate the family and credential before mutation. Consume the predecessor, insert its successor, update family deadlines, and write audit events within one transaction. Expired but unconsumed credentials still hold their slot. The future auth module implements reuse responses, revocation scope, and cookie issuance.
- `desk_migrator` owns schema objects. `desk_runtime` reads the records needed for authorization and uses explicit write grants. It can append both audit types with database-generated event times. It cannot read, update, or delete audit records. `desk_audit_maintenance` is a NOLOGIN group authorized to invoke `desk.prune_auth_audit(retention_days)`. A separately provisioned maintenance login can assume it. It has no broad table grants. A future authorized audit-read path requires separate review. User-facing activity and operational logs stay distinct from restricted audits.

The [attachment data dictionary and content strategy](content-storage.md#attachment-foundation) describe the four tables added by `0003_private_attachments`. Incident submissions can claim existing stage UUIDs in the same transaction. Runtime permissions and table structure remain as defined in that revision.

## Proposed future architecture

The shared ticket root and incident subtype in this diagram exist today. See the [content ER diagram](content-storage.md#future-domain-links-and-retrieval-boundaries) for current attachment links and planned document relationships. Employee service request intake is implemented. Fulfillment, conversations, escalation, SLA clocks, knowledge ingestion, and AI storage are planned. The exact fields depend on the agreed policies for each milestone.

```mermaid
erDiagram
    TICKETS ||--o| INCIDENT_DETAILS : specializes
    TICKETS ||--o| SERVICE_REQUESTS : specializes
    CATALOG_SERVICES ||--o{ CATALOG_FORMS : versions
    CATALOG_FORMS ||--o{ SERVICE_REQUESTS : defines
    TICKETS ||--o{ TICKET_MESSAGES : contains
    TICKETS ||--o{ ASSIGNMENT_EVENTS : records
    TICKETS ||--o{ ESCALATION_EVENTS : records
    TICKETS ||--o{ TICKET_SLA_CLOCKS : tracks
    SLA_POLICIES ||--o{ TICKET_SLA_CLOCKS : govern
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_VERSIONS : versions
    KNOWLEDGE_VERSIONS ||--o{ KNOWLEDGE_CHUNKS : contains
    TICKETS ||--o{ AI_RECOMMENDATIONS : receives
```

Generated conditional UUID columns and deferred reverse foreign keys enforce one matching subtype per ticket. Service request intake is implemented, and future lifecycle extensions remain in the roadmap. Routing and assignment history belong to the shared root. Keep SLA elapsed time across escalation. PostgreSQL owns knowledge access and version metadata. Search indexes are derived. AI recommendation provenance stays distinct from authoritative ticket changes.

Revision `0004_self_registration` adds a restricted account creation function that provisions the employee role when needed. API signup writes the user, role membership, and `register` audit record in one transaction. See the [registration contract](m1-authentication.md#self-service-registration).

Revision `0005_email_identity` introduces email uniqueness and makes usernames optional. It backfills reserved aliases and replaces runtime signup access with the email-specific employee creation function. Downgrade is restricted once email-only users or customized addresses exist.

Revision `0006_knowledge` adds [knowledge articles, categories, and immutable Markdown revisions](knowledge-base.md). The runtime database role has read access and the reviewed import uses the migration role.

Revision `0007_service_catalog` adds [published services and versioned form definitions](service-catalog.md). Runtime access is read-only.

Revision `0008_incident_lifecycle` adds [L1 assignment and resolution](incident-lifecycle.md) with a revision-guarded transaction and append-only audit. Downgrade requires an absence of assignment history.

Revision `0009_service_requests` adds the [employee request subtype and submission audit](service-catalog.md), the separate fulfillment queue, and matching-subtype constraints. Downgrade requires an absence of request history.

Revision `0010_user_avatars` adds [private profile photos](profile-photos.md). The `user_avatars` table uses the user UUID as its primary and foreign key and limits the canonical JPEG to 128 KiB. Account deletion cascades to the photo. Downgrade requires an empty photo table.

## Migration and local seed workflow

Fresh Compose database initialization creates the maintenance group. On a pre-existing local cluster, run this once as the database administrator before upgrading.

```sh
docker compose exec -T postgres psql -X -U postgres -d service_desk -v ON_ERROR_STOP=1 \
  < infrastructure/postgres/20-audit-maintenance.sql
docker compose --profile tools run --rm --build migrate
```

Apply upgrades separately from API startup. The revision upgrades from the empty baseline. Downgrade to the baseline is permitted only when the M1 schema has no data. Use a verified backup or a reviewed forward migration for populated databases.

Mark only an isolated local database for development seeding. After migration, use the interactive prompt and supply a unique, privately generated password of 12–128 characters for each account.

```sh
docker compose exec -T postgres psql -X -U postgres -d service_desk -v ON_ERROR_STOP=1 \
  -c "COMMENT ON DATABASE service_desk IS 'service-desk-development-seed'"
docker compose --profile tools run --rm migrate python -m app.seed --development --prompt
```

For noninteractive seeding, pass JSON on standard input instead of using `--prompt`. The JSON keys are the usernames in the table below. Create any temporary password file with mode `0600` under ignored `.local/` and remove it when it is no longer needed.

| Synthetic accounts | Default access |
| --- | --- |
| `maya`, `jordan`, `priya` | Employees with separate incident ownership. |
| `alex`, `casey` | Agents with explicit L1 intake membership. |
| `riley`, `mina` | Future L2 and L3 personas, provisioned as agents without queue membership until those tiers are implemented. |
| `drew` | Agent without queue membership. |
| `sam`, `avery` | Administrators with no automatic ticket visibility. |
| `taylor`, `quinn` | Disabled employee and disabled L1 agent. |

The seeder requires explicit opt-in, a local host, the migration login, and the database marker. Argon2id hashes all passwords. Stable UUIDs and an advisory lock serialize reruns. Existing names, state, role and queue changes, and password hashes are preserved. Conflicting usernames abort the transaction. The seeder also provides a new and a triaged incident with audit records.

Run the isolated integration suite after `uv sync --locked` in `backend/`.

```sh
bash backend/tests/run_m1_postgres.sh
```

## Verification

The isolated suite passed on two PostgreSQL 17.12 containers. It applied the full migration chain on a fresh database and separately upgraded a database first brought to `0001_foundation`. Both passed Alembic metadata comparison and all 13 backend tests. The suite verified an empty downgrade and re-upgrade, rejected downgrades with seeded data, rejected seeding without the database marker, and confirmed repeatable seeding preserves edited identity and credentials.

Real PostgreSQL checks exercised missing and duplicate incident subtypes, malformed assessments and usernames, retained foreign keys, concurrent reference allocation and rollback gaps, concurrent guarded triage, audit-write rollback, refresh lineage and single-successor races, runtime privilege denials, forced server audit timestamps, and the separate auth retention role. See the [local HTTPS verification](local-first.md#verification-record) for the authentication, incident API, Redis, and browser checks.

## Redis key conventions

Redis is a private, non-evicting, ephemeral counter store. Counter keys use `limiter:v1:<generation>:<operation>:<bucket>[:<keyed-digest>]`. `limiter:v1:generation` holds a keyed marker derived from the durable PostgreSQL generation, and `limiter:v1:recovery-probe` verifies writes during recovery. Identifiers, sources, and family IDs are keyed digests. No raw credentials enter Redis.

The application ACL allows only `PING`, `EVAL`, `GET`, `SET`, `PTTL`, and `INCR` in the `limiter:*` namespace where applicable. Lua compares the generation and updates count and expiry atomically. PostgreSQL persists recovery fences across container restarts. [Accepted limiter policy](m0-authentication-design.md#configurable-limiter-defaults)
