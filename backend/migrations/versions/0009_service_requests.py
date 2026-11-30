"""Persist employee service requests on the shared ticket root."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_service_requests"
down_revision = "0008_incident_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE desk.support_queues DROP CONSTRAINT ck_support_queues_m1_tier,
          ALTER COLUMN tier DROP NOT NULL,
          ADD CONSTRAINT ck_support_queues_tier CHECK (
            (code = 'fulfillment' AND tier IS NULL)
            OR (code <> 'fulfillment' AND tier IS NOT NULL AND tier = 1));
        INSERT INTO desk.support_queues (id, code, name)
        VALUES (gen_random_uuid(), 'fulfillment', 'Service fulfillment');

        ALTER TABLE desk.tickets DROP CONSTRAINT fk_tickets_incident_detail,
          DROP CONSTRAINT ck_tickets_m1_kind,
          DROP CONSTRAINT ck_tickets_reference,
          ALTER COLUMN reference DROP DEFAULT,
          ADD CONSTRAINT ck_tickets_reference CHECK (
            (kind = 'incident' AND reference ~ '^INC-[0-9]{6,19}$')
            OR (kind = 'service_request' AND reference ~ '^REQ-[0-9]{6,19}$')),
          ADD COLUMN incident_id uuid GENERATED ALWAYS AS (
            CASE WHEN kind = 'incident' THEN id END) STORED,
          ADD COLUMN service_request_id uuid GENERATED ALWAYS AS (
            CASE WHEN kind = 'service_request' THEN id END) STORED,
          ADD CONSTRAINT uq_tickets_incident_id UNIQUE (incident_id),
          ADD CONSTRAINT uq_tickets_service_request_id UNIQUE (service_request_id);
        ALTER TABLE desk.incident_details DROP CONSTRAINT fk_incident_details_ticket_id,
          ADD CONSTRAINT fk_incident_details_ticket_id
            FOREIGN KEY (ticket_id) REFERENCES desk.tickets (incident_id);
        ALTER TABLE desk.tickets ADD CONSTRAINT fk_tickets_incident_detail
          FOREIGN KEY (incident_id) REFERENCES desk.incident_details (ticket_id)
          DEFERRABLE INITIALLY DEFERRED;

        CREATE SEQUENCE desk.service_request_reference_seq AS bigint NO CYCLE;
        CREATE FUNCTION desk.assign_ticket_reference() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
        DECLARE n bigint;
        BEGIN
          IF NEW.kind = 'service_request' THEN
            n := nextval('desk.service_request_reference_seq'::regclass);
            NEW.reference := 'REQ-' || lpad(n::text, greatest(6, length(n::text)), '0');
          ELSIF NEW.reference IS NULL THEN
            NEW.reference := desk.next_incident_reference();
          END IF;
          RETURN NEW;
        END
        $$;
        REVOKE EXECUTE ON FUNCTION desk.assign_ticket_reference() FROM PUBLIC;
        CREATE TRIGGER assign_ticket_reference BEFORE INSERT ON desk.tickets
          FOR EACH ROW EXECUTE FUNCTION desk.assign_ticket_reference();
        GRANT USAGE ON SEQUENCE desk.service_request_reference_seq TO desk_runtime;
        GRANT INSERT (kind) ON desk.tickets TO desk_runtime;
    """)
    op.create_table(
        "service_requests",
        sa.Column("ticket_id", sa.Uuid(), primary_key=True),
        sa.Column("service_slug", sa.String(100), nullable=False),
        sa.Column("form_version", sa.Integer(), nullable=False),
        sa.Column("answers", JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'submitted'")),
        sa.ForeignKeyConstraint(["ticket_id"], ["desk.tickets.service_request_id"]),
        sa.ForeignKeyConstraint(
            ["service_slug", "form_version"],
            ["desk.catalog_forms.service_slug", "desk.catalog_forms.version"],
            name="fk_service_requests_form",
        ),
        sa.CheckConstraint("status = 'submitted'", name="ck_service_requests_status"),
        sa.CheckConstraint("jsonb_typeof(answers) = 'object'", name="ck_service_requests_answers"),
        schema="desk",
    )
    op.create_table(
        "service_request_submissions",
        sa.Column("ticket_id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["ticket_id"], ["desk.service_requests.ticket_id"]),
        sa.ForeignKeyConstraint(["actor_id"], ["desk.users.id"]),
        schema="desk",
    )
    op.execute("""
        ALTER TABLE desk.tickets ADD CONSTRAINT fk_tickets_service_request
          FOREIGN KEY (service_request_id) REFERENCES desk.service_requests (ticket_id)
          DEFERRABLE INITIALLY DEFERRED;
        GRANT SELECT ON desk.service_requests TO desk_runtime;
        GRANT INSERT (ticket_id, service_slug, form_version, answers)
          ON desk.service_requests TO desk_runtime;
        GRANT INSERT (ticket_id, actor_id, request_id)
          ON desk.service_request_submissions TO desk_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT FROM desk.tickets WHERE kind = 'service_request') THEN
            RAISE EXCEPTION 'Service request history requires a forward migration';
          END IF;
        END $$;
        ALTER TABLE desk.tickets DROP CONSTRAINT fk_tickets_service_request;
    """)
    op.drop_table("service_request_submissions", schema="desk")
    op.drop_table("service_requests", schema="desk")
    op.execute("""
        ALTER TABLE desk.tickets DROP CONSTRAINT fk_tickets_incident_detail;
        ALTER TABLE desk.incident_details DROP CONSTRAINT fk_incident_details_ticket_id;
        ALTER TABLE desk.tickets DROP COLUMN incident_id, DROP COLUMN service_request_id,
          DROP CONSTRAINT ck_tickets_reference,
          ADD CONSTRAINT ck_tickets_m1_kind CHECK (kind = 'incident'),
          ADD CONSTRAINT ck_tickets_reference CHECK (reference ~ '^INC-[0-9]{6,19}$'),
          ALTER COLUMN reference SET DEFAULT desk.next_incident_reference();
        ALTER TABLE desk.incident_details ADD CONSTRAINT fk_incident_details_ticket_id
          FOREIGN KEY (ticket_id) REFERENCES desk.tickets (id);
        ALTER TABLE desk.tickets ADD CONSTRAINT fk_tickets_incident_detail
          FOREIGN KEY (id) REFERENCES desk.incident_details (ticket_id)
          DEFERRABLE INITIALLY DEFERRED;
        REVOKE INSERT (kind) ON desk.tickets FROM desk_runtime;
        DROP TRIGGER assign_ticket_reference ON desk.tickets;
        DROP FUNCTION desk.assign_ticket_reference();
        DROP SEQUENCE desk.service_request_reference_seq;
        DELETE FROM desk.support_queues WHERE code = 'fulfillment';
        ALTER TABLE desk.support_queues DROP CONSTRAINT ck_support_queues_tier,
          ALTER COLUMN tier SET NOT NULL,
          ADD CONSTRAINT ck_support_queues_m1_tier CHECK (tier = 1);
    """)
