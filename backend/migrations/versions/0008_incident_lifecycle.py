"""Add L1 self-assignment and incident resolution."""

import sqlalchemy as sa
from alembic import op

revision = "0008_incident_lifecycle"
down_revision = "0007_service_catalog"
branch_labels = None
depends_on = None

ASSESSMENT = (
    "(status = 'new' AND impact IS NULL AND urgency IS NULL AND priority IS NULL "
    "AND triaged_at IS NULL) OR "
    "(status {states} AND impact IS NOT NULL AND urgency IS NOT NULL "
    "AND priority IS NOT NULL AND triaged_at IS NOT NULL "
    "AND impact IN ('low', 'medium', 'high') AND urgency IN ('low', 'medium', 'high') "
    "AND priority BETWEEN 1 AND 4)"
)
TRIM_CHARS = (
    r"U&'\0009\000A\000B\000C\000D\0020\00A0\1680"
    r"\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200A\2028\2029\202F\205F\3000\FEFF'"
)
LIFECYCLE = (
    "(status IN ('new', 'triaged') AND assigned_to IS NULL AND assigned_at IS NULL "
    "AND resolution_summary IS NULL AND resolved_at IS NULL) OR "
    "(status = 'assigned' AND assigned_to IS NOT NULL AND assigned_at IS NOT NULL "
    "AND assigned_at >= triaged_at AND resolution_summary IS NULL AND resolved_at IS NULL) "
    "OR (status = 'resolved' AND assigned_to IS NOT NULL AND assigned_at IS NOT NULL "
    "AND assigned_at >= triaged_at AND resolved_at IS NOT NULL "
    "AND resolved_at >= assigned_at AND resolution_summary IS NOT NULL "
    f"AND resolution_summary = btrim(resolution_summary, {TRIM_CHARS}) "
    "AND char_length(resolution_summary) BETWEEN 1 AND 4000)"
)
AUDIT_INTAKE = (
    "(action = 'submitted' AND prior_status IS NULL AND resulting_status = 'new' "
    "AND impact IS NULL AND urgency IS NULL AND priority IS NULL) OR "
    "(action = 'triaged' AND prior_status IS NOT NULL AND prior_status = 'new' "
    "AND resulting_status = 'triaged' AND impact IS NOT NULL AND urgency IS NOT NULL "
    "AND priority IS NOT NULL AND impact IN ('low', 'medium', 'high') "
    "AND urgency IN ('low', 'medium', 'high') AND priority BETWEEN 1 AND 4)"
)
AUDIT_LIFECYCLE = (
    " OR (prior_status IS NOT NULL AND impact IS NULL AND urgency IS NULL "
    "AND priority IS NULL AND ((action = 'claimed' AND prior_status = 'triaged' "
    "AND resulting_status = 'assigned') OR (action = 'resolved' "
    "AND prior_status = 'assigned' AND resulting_status = 'resolved')))"
)
DETAIL = "incident_details"
AUDIT = "incident_audit_events"


def replace_checks(states: str, audit: str) -> None:
    for table, name, check in (
        (DETAIL, "ck_incident_details_assessment", ASSESSMENT.format(states=states)),
        (AUDIT, "ck_incident_audit_events_transition", audit),
    ):
        op.drop_constraint(name, table, schema="desk", type_="check")
        op.create_check_constraint(name, table, check, schema="desk")


def upgrade() -> None:
    op.add_column(DETAIL, sa.Column("assigned_to", sa.Uuid()), schema="desk")
    op.add_column(DETAIL, sa.Column("assigned_at", sa.DateTime(timezone=True)), schema="desk")
    op.add_column(DETAIL, sa.Column("resolution_summary", sa.Text()), schema="desk")
    op.add_column(DETAIL, sa.Column("resolved_at", sa.DateTime(timezone=True)), schema="desk")
    op.create_foreign_key(
        "fk_incident_details_assigned_to",
        DETAIL,
        "users",
        ["assigned_to"],
        ["id"],
        source_schema="desk",
        referent_schema="desk",
    )
    op.create_index("ix_incident_details_assigned_to", DETAIL, ["assigned_to"], schema="desk")
    op.create_check_constraint("ck_incident_details_lifecycle", DETAIL, LIFECYCLE, schema="desk")
    replace_checks("IN ('triaged', 'assigned', 'resolved')", AUDIT_INTAKE + AUDIT_LIFECYCLE)
    op.execute("""
        GRANT UPDATE (assigned_to, assigned_at, resolution_summary, resolved_at)
        ON desk.incident_details TO desk_runtime
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM desk.incident_details WHERE assigned_to IS NOT NULL)
               OR EXISTS (SELECT FROM desk.incident_audit_events
                          WHERE action IN ('claimed', 'resolved')) THEN
                RAISE EXCEPTION 'Incident assignment history requires a forward migration';
            END IF;
        END;
        $$
    """)
    replace_checks("= 'triaged'", AUDIT_INTAKE)
    op.drop_constraint("ck_incident_details_lifecycle", DETAIL, schema="desk", type_="check")
    op.drop_index("ix_incident_details_assigned_to", table_name=DETAIL, schema="desk")
    op.drop_constraint("fk_incident_details_assigned_to", DETAIL, schema="desk", type_="foreignkey")
    for field in ("resolved_at", "resolution_summary", "assigned_at", "assigned_to"):
        op.drop_column(DETAIL, field, schema="desk")
