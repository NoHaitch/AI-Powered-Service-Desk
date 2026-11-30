"""Store service catalog and versioned request forms."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision = "0007_service_catalog"
down_revision = "0006_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_services",
        sa.Column("slug", sa.String(100), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("criteria", sa.Text(), nullable=False),
        sa.Column("preparation", ARRAY(sa.Text()), nullable=False),
        sa.Column("processing_estimate", sa.Text(), nullable=False),
        sa.Column("published", sa.Boolean(), server_default=sa.true(), nullable=False),
        schema="desk",
    )
    op.create_table(
        "catalog_forms",
        sa.Column("service_slug", sa.String(100), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("definition", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["service_slug"], ["desk.catalog_services.slug"], name="fk_catalog_forms_service_slug"
        ),
        sa.CheckConstraint("version > 0", name="ck_catalog_form_version"),
        schema="desk",
    )
    op.execute("GRANT SELECT ON desk.catalog_services, desk.catalog_forms TO desk_runtime")


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM desk.catalog_services) THEN
                RAISE EXCEPTION 'Published catalog requires a forward migration';
            END IF;
        END;
        $$
    """)
    op.drop_table("catalog_forms", schema="desk")
    op.drop_table("catalog_services", schema="desk")
