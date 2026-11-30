# ADR 0012 — Private profile photos

**Status:** Accepted

**Date:** 2026-11-29

A profile picture is optional. Users manage only their own photo. A photo appears to the account holder and on tickets or requests where the person is the requester or current assignee, when the viewer already has permission to read that ticket. There is no public photo directory. Disabled accounts show initials to other users.

Use Pillow to decode JPEG or PNG up to 2 MiB, reject animated or oversized source images, and store only a center-cropped 256×256 JPEG. Encoding fresh pixels strips the original metadata. Store one bounded image per user in PostgreSQL so replacement and removal are atomic and participate in database backup and restore. This small fixed-size profile asset is a deliberate exception to file-volume storage for ticket attachments. No original uploads or external avatar URLs are retained.

See the [profile photo contract](../architecture/profile-photos.md).
