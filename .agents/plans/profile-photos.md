# Private profile photos

Ship owner-only photo upload and removal with a 2 MiB JPEG/PNG cap, bounded Pillow decoding, and normalized JPEG storage. Reuse current ticket-read checks for pictures shown alongside the requester and assignee. Apply the approved one-row PostgreSQL storage policy and keep the existing attachment volume separate.

Verify old and fresh migrations, invalid images and CSRF, unauthorized ticket-photo access, initials and removal, successful upload, and display in the navbar and ticket People section. Verify through real PostgreSQL and Chromium behind local HTTPS. See the [approved profile photo decision](../../docs/decisions/0012-private-profile-photos.md).
