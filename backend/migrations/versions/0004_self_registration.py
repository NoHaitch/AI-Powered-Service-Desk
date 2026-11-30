"""Allow atomic employee self-registration through a restricted function."""

from alembic import op

revision = "0004_self_registration"
down_revision = "0003_private_attachments"
branch_labels = None
depends_on = None

ACTIONS = "'login', 'refresh', 'reuse', 'logout', 'revoke', 'limiter_recovery'"


def upgrade() -> None:
    op.drop_constraint("ck_auth_audit_events_action", "auth_audit_events", schema="desk")
    op.create_check_constraint(
        "ck_auth_audit_events_action",
        "auth_audit_events",
        f"action IN ({ACTIONS}, 'register')",
        schema="desk",
    )
    op.execute("""
        CREATE FUNCTION desk.register_employee(
            login_name text, name_for_display text, credential_hash text
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
            new_user uuid;
        BEGIN
            INSERT INTO desk.users (id, username, display_name, password_hash)
            VALUES (gen_random_uuid(), login_name, name_for_display, credential_hash)
            ON CONFLICT ON CONSTRAINT uq_users_username DO NOTHING
            RETURNING id INTO new_user;

            IF new_user IS NOT NULL THEN
                INSERT INTO desk.roles (id, code) VALUES (gen_random_uuid(), 'employee')
                ON CONFLICT (code) DO NOTHING;
                INSERT INTO desk.user_roles (user_id, role_id)
                VALUES (new_user, (SELECT id FROM desk.roles WHERE code = 'employee'));
            END IF;
            RETURN new_user;
        END;
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION desk.register_employee(text, text, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION desk.register_employee(text, text, text) TO desk_runtime")


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM desk.auth_audit_events WHERE action = 'register') THEN
                RAISE EXCEPTION 'Retained registration history requires a forward migration';
            END IF;
        END;
        $$
    """)
    op.execute("DROP FUNCTION desk.register_employee(text, text, text)")
    op.drop_constraint("ck_auth_audit_events_action", "auth_audit_events", schema="desk")
    op.create_check_constraint(
        "ck_auth_audit_events_action",
        "auth_audit_events",
        f"action IN ({ACTIONS})",
        schema="desk",
    )
