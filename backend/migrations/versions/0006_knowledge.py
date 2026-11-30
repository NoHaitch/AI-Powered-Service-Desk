"""Store the published Markdown catalog and its revisions."""

import sqlalchemy as sa
from alembic import op

revision = "0006_knowledge"
down_revision = "0005_email_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_categories",
        sa.Column("name", sa.String(80), primary_key=True),
        schema="desk",
    )
    op.create_table(
        "knowledge_articles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("published", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.UniqueConstraint("slug", name="uq_knowledge_articles_slug"),
        schema="desk",
    )
    op.create_table(
        "knowledge_revisions",
        sa.Column("article_id", sa.Uuid(), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("updated", sa.Date(), nullable=False),
        sa.Column("service", sa.String(100)),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column(
            "imported_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["desk.knowledge_articles.id"],
            name="fk_knowledge_revisions_article_id",
        ),
        sa.ForeignKeyConstraint(
            ["category"],
            ["desk.knowledge_categories.name"],
            name="fk_knowledge_revisions_category",
        ),
        sa.CheckConstraint("number > 0", name="ck_knowledge_revision_positive"),
        schema="desk",
    )
    op.execute("""
        GRANT SELECT ON desk.knowledge_articles, desk.knowledge_categories,
        desk.knowledge_revisions TO desk_runtime
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM desk.knowledge_articles) THEN
                RAISE EXCEPTION 'Published knowledge requires a forward migration';
            END IF;
        END;
        $$
    """)
    op.drop_table("knowledge_revisions", schema="desk")
    op.drop_table("knowledge_articles", schema="desk")
    op.drop_table("knowledge_categories", schema="desk")
