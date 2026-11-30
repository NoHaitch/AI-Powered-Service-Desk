# ADR 0008 — Published Markdown knowledge revisions

**Status:** Accepted for the read-only knowledge catalog.

Move the employee-facing catalog forward with the 18 reviewed synthetic articles. Keep editing, uploads, and retrieval indexes in their planned milestones.

Keep the editable Markdown sources in Git. Import each changed source as a PostgreSQL revision containing the title, summary, category, article date, optional service slug, Markdown body, source SHA-256, and import timestamp. Article UUIDs and slugs remain stable. A reviewed import appends a revision, and repeated imports of identical file contents at the current revision make no changes. Removing a file from Git leaves the published article available until an explicit withdrawal.

PostgreSQL owns the published body, metadata, and employee access boundary. Serving Markdown directly from Docker files would require coordinating file versions and database metadata on every publication and restore. A published revision can be backed up with its identity and metadata in a normal database backup. Future retrieval can use the article UUID and revision number to trace excerpts to that revision, while retaining checks against current publication and access rules.

See the [knowledge catalog contract](../architecture/knowledge-base.md).
