# Employee service requests

Deliver the approved employee workflow from service catalog form to Submitted request and My Tickets. Use the shared ticket root, separate fulfillment queue, sequence-generated REQ reference, immutable catalog version, structured answer JSONB, restricted submission audit, and private attachment link. Require a current employee session and CSRF for writes. Keep collected answers for the ticket lifetime and require a reload on stale form versions.

Verify submission, catalog validation, stale forms, private requester reads, and transactional rollback on audit failure through disposable real PostgreSQL and HTTPS. Exercise optional attachment upload, download, My Tickets, and historic answers in Chromium. Preserve incident flows and migration of existing incidents. Fulfillment staff workflows, approvals, and SLAs remain in the roadmap.
