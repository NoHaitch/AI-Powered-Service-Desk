# ADR 0013 — Workspace statistics scope

**Status:** Accepted

**Date:** 2026-11-29

Reviewers need to see the volume and status of the incidents their queue handles. Administrators need an organization-wide overview for planning.

An active agent with current L1 membership sees incident aggregates for the authorized intake queue and a count of their own open assignments. An agent without the membership gets an empty scoped response. An administrator sees organization-wide counts by ticket type and status. An account with both roles receives the administrator aggregate and can open the intake queue if its membership allows it.

The new read endpoint returns counts only. It does not return ticket identifiers, titles, requester names, or attachments. Existing role, queue, and ownership rules still govern record access. This supports administrative oversight without granting access to individual tickets.

See the [workspace overview contract](../architecture/frontend-experience.md#workspace-overview).
