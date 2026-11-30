# ADR 0011 — Employee service request intake

**Status:** Accepted for the employee workflow.

**Date:** 2026-11-29

Service catalog browsing already serves versioned forms. Employees also need to submit requests and see the answers and reference afterward. Use the shared ticket identity to support attachments and later fulfillment. Route requests to the separate fulfillment queue with an initial Submitted state. The incident queue and assessment keep their existing rules.

Link each request to the published form version and keep its validated answers for the life of the ticket. Reject a superseded version and reload the current form before allowing submission. This avoids accepting requirements that changed while the employee was filling out the form. Historic answers use the stored version to recover the labels and field order.

Keep staff workflow, approval, SLA, and retention exceptions for their separate design. See the [catalog API and storage contract](../architecture/service-catalog.md).
