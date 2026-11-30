# Content and storage architecture

The private attachment foundation, read-only service catalog, and published knowledge base are implemented. Service request submission, editorial workflows, ingestion, and AI search follow their respective milestones. The incident report supports private attachments, and the incident detail page offers authorized downloads. [Attachment ADR](../decisions/0006-private-content-storage.md) · [Database schema](database-schema.md)

## Data ownership

| Content | Authority and storage |
| --- | --- |
| Identities, tickets, roles, permissions, conversations and notes | PostgreSQL owns structured state and text. Store plain text or restricted Markdown in domain records. Apply owner, queue, and message visibility checks to each access. |
| Binary files | PostgreSQL owns metadata and domain links. Immutable bytes live in the private Docker volume. A provider interface isolates filesystem operations from application logic. Future object storage can implement the same interface without moving access checks. |
| Catalog form definitions and submissions | The [live catalog](service-catalog.md) serves immutable, versioned JSON Schema definitions. The future submission workflow will store validated answers as JSONB referencing the exact published version. Keep requester, category, status, queue and other workflow or filtering fields relational. |
| Knowledge articles | The [read-only catalog](knowledge-base.md) stores published Markdown revisions, dates, and categories in PostgreSQL and keeps editable sources in Git. Tags, editorial workflows, and revision-specific image links remain planned. The restricted renderer treats raw HTML as text. |
| Knowledge documents | Proposed for M3. Store immutable uploaded originals in the private volume. Store extracted text, extraction state, content hashes, source version, extractor version, and location provenance in PostgreSQL. Administrative approval controls publication and retrieval eligibility. |
| Hybrid retrieval | Future chunks derive from approved source versions and retain text offsets, headings or page references and a chunker version. Dense and sparse indexes are rebuildable projections. Record index and model versions, apply ACLs to both retrieval paths, and recheck source eligibility before returning excerpts or answers. |

## Attachment foundation

[Profile photos](profile-photos.md) are a small fixed-size account asset stored separately in PostgreSQL. Ticket attachments continue to use the private Docker volume.

The shared ticket UUID allows both incidents and future service requests to use the same link. `attachment_objects` owns uploader, provider, opaque UUID storage key, display name, validated media type, reserved byte count, SHA-256, state, and times. `ticket_attachments` has FKs to both entities and permits one ticket link per object. `attachment_audit_events` records successful lifecycle actions with server time and request correlation. Its runtime grants permit append only. `attachment_quota_guard` supplies the reservation lock. The tables carry no file bytes.

A committed reservation comes before writing. The service validates and hashes a bounded local input, syncs the new file and directory, and publishes without replacing an existing object. A stage holds the uploader lock and locks its reservation. Linking locks the ticket and staged rows, checks owner, expiry and count/byte caps, and writes links and audit events in the caller's transaction. A rollback keeps the staged file available. A retry of a reservation can clear bytes left by an interrupted stage. An expired or cancelled stage is deleted under the same row lock and its metadata tombstone remains. The bounded expiration operation supports dry run and skips locked rows. An operational scheduler, inventory reconciliation for restore anomalies, and a backup/restore exercise are deferred; never automatically purge unrecognized files or linked metadata.

The provider validates UUID keys, uses directory-relative operations and no-follow opens on Linux, and verifies size and SHA-256 before exposing linked bytes to its caller. Attachment endpoints check the current incident owner or L1 queue grant before reading linked file metadata or bytes. JPEG/PNG are decoded by Pillow under a pixel limit. TXT/LOG accept validated UTF-8 plain text and CSV accepts validated UTF-8 text with the CSV media type. CSV is delivered as a download and should be handled as untrusted data by consumers. Complex document formats require a separate security review.

| Setting suffix under `DESK_ATTACHMENTS_` | Default |
| --- | --- |
| `ROOT` | `/var/lib/service-desk/attachments` |
| `MAX_FILE_BYTES` | 10 MiB |
| `MAX_TICKET_COUNT`, `MAX_PENDING_COUNT` | 5 each |
| `MAX_TICKET_BYTES`, `MAX_PENDING_BYTES` | 50 MiB each |
| `MAX_STORAGE_BYTES`, `MIN_FREE_BYTES` | 2 GiB, 64 MiB |
| `STAGING_SECONDS`, `MAX_IMAGE_PIXELS` | 86,400, 16 million |

The API's approved Compose volume is private to the backend, whose root filesystem remains read-only. No cloud client or additional storage container is required. The application quota excludes PostgreSQL metadata and does not replace a host filesystem quota. Keep attached files for the life of their ticket. Restrict access to the volume and backups. Pause writes and cleanup, drain uploads, and capture PostgreSQL and the volume as a coordinated backup. Restore into isolation and compare the metadata manifest, lengths and checksums before enabling downloads. Linked missing or corrupted bytes should be investigated and recovered from verified backups.

## Incident report attachments

Employees can choose or drop optional files into Report an incident, see transfer progress and validation status, and retry or remove files before submitting. Once the incident saves, its requester and current L1 queue members can download the files from the ticket detail page. The filename is shown as plain text and served as a download. The stage UUID can be used only by its uploader, expires after 24 hours by default, and can be claimed once.

| Request | Result |
| --- | --- |
| `GET /api/v1/attachments/limits` | Return the employee form's extension, per-file, count, and total limits. |
| `POST /api/v1/attachments/staged` | Reserve one upload using `filename`, `media_type`, and `size` in bytes. Returns `201` with its public UUID. |
| `PUT /api/v1/attachments/staged/{id}/content` | Upload `application/octet-stream` with the reserved Content-Length. Returns `204` after validation and staging commit. Repeating a completed stage is safe. |
| `DELETE /api/v1/attachments/staged/{id}` | Cancel an owned unpublished stage and release its quota. Returns `204`. |
| `POST /api/v1/incidents` | Optional `attachment_ids`. The incident, links, and audits commit together. A failed claim leaves valid staged files eligible for retry. |
| `GET /api/v1/incidents/{id}/attachments` | List the linked UUIDs, names, byte counts, and validated media types. |
| `GET /api/v1/incidents/{id}/attachments/{attachment_id}` | Download verified bytes with a safe filename, no-store, nosniff, and attachment disposition. |

All endpoints require live account authorization. Mutations require the configured HTTPS origin and CSRF token. Unknown, mismatched, or out-of-scope links return `404`. Unsupported, corrupt, or oversized upload data is rejected before linking. An authorized request for a missing or corrupted linked file receives a safe `503`. The HTML UI and API never expose internal storage keys or digests.

Nginx keeps the existing 32 KiB general request limit and accepts up to 100 MiB on the raw upload route. The API enforces the actual configured file limit, authenticated reservation, exact size, a 60-second body deadline, and per-worker limits of four concurrent uploads and eight downloads. Upload bodies are spooled to private temporary files. The provider stores validated bytes in the named volume.

Run staged-file expiry in the backend container to reclaim storage and quota from abandoned uploads. Preview first. Each invocation processes at most 100 candidates.

```sh
docker compose exec backend python -m app.attachments.cleanup
docker compose exec backend python -m app.attachments.cleanup --apply
```

Existing-ticket uploads require a separate decision on allowed states and actors. Employee service request forms reuse staged uploads and authorize downloads through the request owner. [Service request contract](service-catalog.md#api)

## Future domain links and retrieval boundaries

```mermaid
erDiagram
  TICKETS ||--o{ TICKET_ATTACHMENTS : has
  ATTACHMENT_OBJECTS ||--o| TICKET_ATTACHMENTS : links
  TICKET_MESSAGES ||--o{ MESSAGE_ATTACHMENTS : has
  ATTACHMENT_OBJECTS ||--o{ MESSAGE_ATTACHMENTS : links
  KNOWLEDGE_ARTICLES ||--o{ ARTICLE_REVISIONS : versions
  ARTICLE_REVISIONS ||--o{ REVISION_IMAGES : illustrates
  ATTACHMENT_OBJECTS ||--o{ REVISION_IMAGES : links
  KNOWLEDGE_DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
  DOCUMENT_VERSIONS ||--|| ATTACHMENT_OBJECTS : sources
  DOCUMENT_VERSIONS ||--o{ KNOWLEDGE_CHUNKS : derives
  ARTICLE_REVISIONS ||--o{ KNOWLEDGE_CHUNKS : derives
  KNOWLEDGE_CHUNKS ||--o{ INDEX_RECORDS : projects
  GENERATION_JOBS ||--o{ GENERATED_FILES : produces
  ATTACHMENT_OBJECTS ||--o{ GENERATED_FILES : links
  CATALOG_SERVICES ||--o{ SERVICE_FORM_VERSIONS : defines
  SERVICE_FORM_VERSIONS ||--o{ SERVICE_REQUESTS : validates
```

The ticket attachment link and storage root are implemented. The read-only article catalog implements article, revision, and category records. Each future association must use real parent foreign keys and inherit authorization from that parent. Internal notes and their attachments must stay out of employee-visible listing and download paths. Generated artifacts should inherit the generating job's authorized audience and explicit expiry. Keep storage object identity separate from permission decisions, and avoid cross-domain deduplication of private files.

**Private ticket files are excluded from the knowledge corpus.** Knowledge ingestion uses explicit approved article revisions and document versions. Publication withdrawal, version replacement, and permission changes must affect retrieval immediately at the authoritative access boundary even if an index update is delayed. Preserve citation provenance through rebuilds. No extraction, chunking, embedding, retrieval, or AI pipelines are implemented here.

## Verification commands

After installing the locked backend environment, run the disposable PostgreSQL suite and the named-volume check from the repository root.

```sh
bash backend/tests/run_m1_postgres.sh
docker compose build backend
bash backend/tests/run_attachment_volume.sh
bash backend/tests/run_m1_auth_https.sh
```

Both the fresh and baseline-upgrade paths passed Alembic metadata comparison and all 27 backend tests on isolated PostgreSQL 17.12. The tests cover invalid names, sizes, text and images, corrupt bytes and symlinks, cross-owner stage and claim rejection, cross-ticket open rejection, rollback and expiry, concurrent reservation quota, and restricted audit reads. Ruff, mypy, Compose rendering, and the backend image build passed. The locked Linux dependency audit found no known advisories.

The passing volume check uses two separate non-root backend containers with a read-only root filesystem and the same disposable volume. It checks the surviving file's bytes and digest. It does not exercise HTTP delivery or a coordinated database/volume restore.

The incident report integration passed both PostgreSQL paths with 36 checks each. The Nginx HTTPS suite passed 24 Python checks and seven Chromium journeys. The HTTPS API scenario exercised reservation, uploads above 32 KiB, cancel and retry, cross-user denial, invalid payloads, transactional rollback, authorized download headers, backend recreation, and integrity failure after modifying stored bytes. Seven Chromium journeys also passed through the Vite HTTPS proxy. Both browser runs verified attachment selection, upload progress, removal, drag and drop, incident creation, and byte-for-byte download. A coordinated backup and restore exercise remains to be done.

## Decisions for review before workflow implementation

- **Existing ticket uploads:** Recommend requester uploads on their own active incident, and L1 uploads only with a current queue grant. Reject closed-ticket uploads and define whether adding files advances the ticket revision. Only approved live authorization can enable routes.
- **Catalog schema contract:** The catalog pins JSON Schema Draft 2020-12 and a restricted first set of field widgets. Keep historical answers tied to their form version. Decide whether an already-open form can submit against a superseded version or must reload. Review field access and retention before accepting sensitive answers.
- **Publication and generated files:** Recommend explicit draft/review/published/retired revision states and version-specific approval for retrieval. Confirm publisher and reader roles, rules for visibility changes, and TTLs for generated files before those workflows are built.
