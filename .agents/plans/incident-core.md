# Backend incident core

Extend the accepted incident flow with L1 self-assignment and assignee-only resolution. Keep the shared ticket identity, priority matrix, owner and queue checks, and restricted audit table. The accepted rules and rationale are in the [lifecycle decision](../../docs/decisions/0010-l1-incident-assignment-and-resolution.md).

Add `assigned` and `resolved` states with durable assignee, timestamps, and a requester-visible resolution summary. Require an explicit current revision for claim and resolve. Preserve legacy triage requests and the default New queue. Expose status filters and authorized incident details through the existing backend. Reassignment, closure, reopening, pending, escalation, SLA, and frontend integration belong to separate increments.

Verify the priority matrix, strict payload validation, owner and L1 visibility, invalid and stale transitions, CSRF, revoked queue grants, concurrent claims and resolutions, and rollback on a failed audit insert. Exercise both fresh and populated upgrades on PostgreSQL and run the existing HTTPS regression and Chromium suites. Record outcomes in the [backend lifecycle guide](../../docs/architecture/incident-lifecycle.md).
