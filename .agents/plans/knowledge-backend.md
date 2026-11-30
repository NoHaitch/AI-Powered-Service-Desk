# Backend knowledge base proposal

Status: approved and implemented. See the [catalog contract](../../docs/architecture/knowledge-base.md).

## Scope

Move the 18 existing Markdown articles behind the backend. Preserve article links, dates, category filtering, ten results per page, debounced search, rendered tables and lists, article outline, and support card. Keep the current employee portal access boundary. Keep editing, uploads, ingestion, embeddings, and AI in their existing roadmap stages.

## Storage and delivery

Keep Markdown files in Git as editable corpus sources. Import published revisions into PostgreSQL with stable article IDs and slugs, normalized categories, title, summary, revision dates, and SHA-256 provenance. PostgreSQL serves published text and metadata, using one authoritative read path for content and authorization. A transactional opt-in import can preserve unchanged revisions on repeat runs and append a revision for a changed source. Missing source files require an explicit withdrawal decision before the published revision is removed.

Keeping serving text in the database follows the existing content storage design. Serving files directly would require coordinated synchronization and recovery of files and database metadata. A future retrieval index can derive chunks and citations from approved revision IDs and checksums. Private ticket attachments are outside the corpus.

Expose authenticated list/search and detail operations. Filter before results, excerpts, and counts are returned. Keep Markdown rendering restricted and use server-side pagination with stable ordering.

## Acceptance and verification

Verify migration and repeat imports on PostgreSQL, preserved URLs and metadata, deterministic search and category filtering, inaccessible nonpublished content, safe Markdown rendering, and the portal journey through local HTTPS. Use the existing corpus with no new runtime dependency unless one is independently justified and approved. Synchronize storage architecture, roadmap, API docs, and project state with the approved result.
