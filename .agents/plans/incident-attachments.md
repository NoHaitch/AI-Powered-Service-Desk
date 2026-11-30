# Incident report attachment delivery

Extend the [approved private storage foundation](../../docs/decisions/0006-private-content-storage.md) through the live incident report and detail pages. Reuse PostgreSQL reservations, validated volume storage, session/CSRF protection, and scoped incident reads. Use JSON metadata, a bounded raw byte request, an atomic staged-object claim during incident submission, and download-only delivery with a verified digest. Keep the extra ingress body allowance restricted to the upload route.

Add reusable selection, drag-and-drop, progress, retry, removal, and download components with English and Indonesian attachment copy. Preserve the optional no-file form. Service request submission, uploads to already-created tickets, message links, ingestion, and malware scanning remain separate.

Verify fresh PostgreSQL, old-schema upgrades, private permissions, malformed and cross-owner inputs, audit rollback, retry, cancellation, container recreation, integrity failure, existing journey regressions, and browser selection, drop, progress, removal, persistence, and download. Document manual staged-file expiry and coordinated backup requirements in the [attachment architecture](../../docs/architecture/content-storage.md).
