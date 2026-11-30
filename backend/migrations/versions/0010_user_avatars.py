"""Store canonical private profile photos."""

import sqlalchemy as sa
from alembic import op

revision = "0010_user_avatars"
down_revision = "0009_service_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_avatars",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("image", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["desk.users.id"], ondelete="CASCADE"),
        sa.CheckConstraint("octet_length(image) BETWEEN 1 AND 131072", name="ck_user_avatars_size"),
        schema="desk",
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON desk.user_avatars TO desk_runtime")
    op.execute("GRANT UPDATE (image) ON desk.user_avatars TO desk_runtime")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM desk.user_avatars) THEN
            RAISE EXCEPTION 'Profile photos require a forward migration';
          END IF;
        END $$;
    """)
    op.drop_table("user_avatars", schema="desk")
