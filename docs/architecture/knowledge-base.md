# Read-only knowledge base

The portal reads the latest published Markdown revisions from PostgreSQL. The 18 original Markdown files are the initial reviewed corpus at `backend/app/knowledge/corpus/`. Each source has front matter for `title`, `summary`, `category`, `updated` (YYYY-MM-DD), and an optional `service` slug. The filename supplies the article slug and preserves the existing portal URL.

| Table | Responsibility |
| --- | --- |
| `knowledge_categories` | Canonical category names shared by revisions. |
| `knowledge_articles` | Stable UUID, unique slug, and publication state. |
| `knowledge_revisions` | Article UUID and revision number, title, summary, category, date, optional service slug, Markdown, source SHA-256, and UTC import timestamp. |

The catalog displays the article's authored date. The import timestamp records when the service stored that revision. Import publishes new articles and appends changed revisions transactionally. An identical current source is skipped. Import preserves withdrawals and leaves absent files alone. Review the [storage decision](../decisions/0008-published-knowledge-revisions.md) before adding editorial workflows.

## Operating the local catalog

Use the same Compose project and environment selection for each step.

```sh
docker compose build backend frontend
docker compose --profile tools run --rm migrate
docker compose --profile tools run --rm migrate python -m app.knowledge.import_corpus
docker compose up -d --wait
```

The import uses the migration role over the private database network. The API database user can read knowledge tables. Article editing happens in reviewed Git sources followed by an explicit import. User-facing editing, uploads, and indexing remain planned.

## API and access

| Request | Result |
| --- | --- |
| `GET /api/v1/knowledge?q=&category=&page=1` | Ten published results per page with slug, title, summary, category, authored date, available categories, and filtered total. Results are sorted by title and slug. |
| `GET /api/v1/knowledge/{slug}` | Published detail with metadata, Markdown body, optional service slug, and revision number. |

Both routes require an active user with the employee role. An unpublished article is omitted from search and returns `404` on direct lookup. Search matches title, summary, category, and body using case-insensitive literal matching. The frontend debounces input, renders Markdown as safe content, and retains the section outline.

Corpus metadata and text can later supply approved chunks and citation provenance. Keep private ticket evidence outside that corpus. Use currently published and authorized revisions when introducing retrieval.

## Verification

The fresh and baseline-upgrade PostgreSQL suites each passed 34 checks, including repeat imports, revision history, and runtime write denial. The HTTPS API suite passed 21 checks, including metadata, stable pagination, anonymous and administrator denial, and unpublished article filtering. The corrected browser run passed all five journeys, including the knowledge search and outline. The persistent local stack imported 18 revisions and added zero on its second import.
