# Email account identifiers and signup password rules

Use normalized unique email for new employee accounts and routine sign-in. Keep username sign-in for active administrators with an existing username. Migrate legacy identities to reserved aliases and apply the user-supplied administrator email to the local database through an operator update. Preserve identity IDs, existing password hashes, tickets, and authorization grants.

Require 12–128 characters, an uppercase ASCII letter, and a digit for new signup passwords. Scope signup to existing employee privileges. Address verification and broader enterprise eligibility remain separate.

Verify fresh and upgrade migrations, role-restricted username fallback, case-insensitive email uniqueness, weak password rejection, and the disposable Chromium signup journey. Document the contract in [M1 authentication operations](../../docs/architecture/m1-authentication.md#email-sign-in-and-migration).
