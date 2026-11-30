# Employee self-registration

Implement visitor signup in the trusted local HTTPS application. Grant employee access immediately so users can report and track their own incidents. Keep staff provisioning separate and collect only display name, username, and password. Use the existing login after account creation.

Reuse exact-origin and request checks, Redis admission and cooldown, the bounded Argon2id worker pool, and transaction-scoped audits. Use a fixed employee-creation PostgreSQL function and uniqueness enforcement. A taken username produces a throttled availability error. Review public signup separately before changing ingress exposure.

Verify migration on fresh and existing databases, duplicate concurrency, rejected cross-origin and overposted requests, role isolation, throttling, and the full browser journey through HTTPS. Document the contract in [M1 authentication operations](../../docs/architecture/m1-authentication.md#self-service-registration).
