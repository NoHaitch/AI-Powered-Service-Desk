# ADR 0010: L1 incident assignment and resolution

**Status:** Accepted

**Date:** 2026-11-28

## Context

The first incident slice ends in Triaged with a computed priority and an L1 queue. L1 needs a way to take individual ownership and record the result of its work. Queue authorization and priority already have separate contracts.

## Decision

An active agent in the incident's L1 queue can self-assign a Triaged incident. Only the assigned agent, with current L1 access, can move it from Assigned to Resolved and provide a requester-visible plain-text resolution summary. The assignment remains on the resolved incident as attribution. The requester sees the assignee's display name and the assignment and resolution details. Staff with queue access additionally see the assignee UUID and ticket revision.

Keep assignment and resolution on the incident subtype. Preserve the existing shared ticket identity, queue, assessment, and priority. Serialize state changes through the ticket revision and write the restricted audit event in the same transaction. The claim and resolve APIs require the revision most recently read by the caller.

## Alternatives and consequences

Supervisor dispatch would require a permission and reassignment policy. Allowing any queue member to resolve an incident would bypass individual accountability. Self-assignment gives L1 a usable first workflow with explicit ownership.

If the assignee loses queue access, the incident remains assigned and that agent cannot resolve it. Handling those cases through reassignment requires a separate policy. Closure, reopening, pending states, escalation, and SLA timing remain separate decisions. Future service requests can develop their own assignment rules before any shared ownership fields move to the ticket root.

See the [incident lifecycle backend contract](../architecture/incident-lifecycle.md) and the [shared ticket decision](0005-shared-ticket-identity.md).
