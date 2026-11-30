"""Use normalized email for employee identities."""

import sqlalchemy as sa
from alembic import op

revision = "0005_email_identity"
down_revision = "0004_self_registration"
branch_labels = None
depends_on = None

EMAIL_CHECK = """char_length(email) <= 254 AND email COLLATE "C" = lower(email COLLATE "C")
AND email COLLATE "C" ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'"""


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.Text(), nullable=True), schema="desk")
    op.execute("""
        UPDATE desk.users SET email = CASE
            WHEN username COLLATE "C" ~ '^[a-z0-9_+-]+([.][a-z0-9_+-]+)*$'
            THEN username || '@example.invalid'
            ELSE id::text || '@legacy.example.invalid'
        END
    """)
    op.alter_column("users", "email", nullable=False, schema="desk")
    op.alter_column("users", "username", nullable=True, schema="desk")
    op.create_unique_constraint("uq_users_email", "users", ["email"], schema="desk")
    op.create_check_constraint("ck_users_email", "users", EMAIL_CHECK, schema="desk")
    op.execute(
        "REVOKE EXECUTE ON FUNCTION desk.register_employee(text, text, text) FROM desk_runtime"
    )
    op.execute("""
        CREATE FUNCTION desk.register_employee_by_email(
            login_email text, name_for_display text, credential_hash text
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE new_user uuid;
        BEGIN
            INSERT INTO desk.users (id, email, display_name, password_hash)
            VALUES (gen_random_uuid(), login_email, name_for_display, credential_hash)
            ON CONFLICT ON CONSTRAINT uq_users_email DO NOTHING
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
    op.execute("""
        REVOKE ALL ON FUNCTION desk.register_employee_by_email(text, text, text) FROM PUBLIC
    """)
    op.execute("""
        GRANT EXECUTE ON FUNCTION desk.register_employee_by_email(text, text, text) TO desk_runtime
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM desk.users WHERE username IS NULL
                OR email <> username || '@example.invalid') THEN
                RAISE EXCEPTION 'Email accounts require a forward migration';
            END IF;
        END;
        $$
    """)
    op.execute("DROP FUNCTION desk.register_employee_by_email(text, text, text)")
    op.execute("GRANT EXECUTE ON FUNCTION desk.register_employee(text, text, text) TO desk_runtime")
    op.alter_column("users", "username", nullable=False, schema="desk")
    op.drop_column("users", "email", schema="desk")
