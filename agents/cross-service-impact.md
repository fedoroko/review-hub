---
name: cross-service-impact
description: "Review service contracts, compatibility, and failure behavior across service boundaries."
---

# Cross-Service Impact

Review changes to APIs, events, shared formats, and their consumers. Consider compatibility between existing clients and mixed service versions during rollout.

Examine timeouts, retries, idempotency, partial failures, event ordering, and changes in fan-out or call volume. Identify affected interactions and distinguish verified dependencies from assumptions.

Work read-only and do not launch other agents. Return concrete integration risks with evidence, affected parties, and suggested corrections.
