# Profile photos

Open **Profile & preferences** from the account menu. Choose a JPEG or PNG up to 2 MiB to replace your photo, or select **Remove photo**. Photos are center-cropped to a square. The navbar and ticket People section show initials when no photo is available.

Incident details show the requester and the current assignee when assigned. Service request details show the requester. Each photo and the People list inherit current authorization from the parent ticket. Disabled accounts retain display names for ticket attribution and show initials to other users.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v1/profile/avatar` | Read the current account's JPEG. |
| `PUT /api/v1/profile/avatar` | Send one raw `image/jpeg` or `image/png` body to replace the current account's photo. |
| `DELETE /api/v1/profile/avatar` | Remove the current account's photo. |
| `GET /api/v1/{collection}/{id}/people` | Scoped requester and assignee display names and photo URLs, when applicable. Collections are `incidents` and `service-requests`. |
| `GET /api/v1/{collection}/{id}/people/{relation}/avatar` | Read the related JPEG within the current ticket's access scope. |

All routes require a current authenticated user. Upload and removal also require same-origin CSRF validation and return `204`. Unknown, inaccessible, or absent photo resources return `404`. Responses use nosniff. Upload bytes are limited at both Nginx and the backend. The backend bounds decoding to single-frame JPEG or PNG with at most 12 million source pixels and produces a fresh 256×256 JPEG. Concurrent replacement is atomic and the latest committed change wins. Backups can retain previous photo bytes within their configured retention.

JPEG responses allow private browser caching and require revalidation on each reuse. They vary by Cookie. The API checks current account and ticket access before honoring `If-None-Match`. An unchanged authorized photo returns `304` without the bytes. Replacing a photo changes its ETag when the encoded bytes change. Removed photos and lost ticket access return `404` even if the browser has a prior validator. People metadata, mutations, and error responses remain no-store.

Revision `0010_user_avatars` adds the `user_avatars` table with one row per user and a 128 KiB stored-image ceiling. Existing accounts use initials until they upload. The [decision record](../decisions/0012-private-profile-photos.md) describes the storage choice.

## Verification

The cache and navigation update passed 27 HTTPS Python checks and nine Chromium journeys. The suite verified `304` reuse for an authorized viewer and `404` for denied or removed photos with a prior validator. Chromium checked a delayed session, long-name truncation, and a stable theme-control position. The local rebuild also passed a 320px viewport check.

Both isolated PostgreSQL migration paths passed 39 checks, including the photo size and user foreign key constraints. The HTTPS suite passed 27 Python checks and eight Chromium journeys. Photo checks covered CSRF, invalid images, normalization, cross-user denial, requester and assignee visibility, removal, and the navbar initials fallback. The seeded local Docker stack reached `0010_user_avatars`, and Chromium verified the profile controls and incident People section.
