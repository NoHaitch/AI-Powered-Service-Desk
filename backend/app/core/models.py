"""Register persistence metadata for Alembic and schema verification."""

from app.attachments import models as attachments
from app.audit import models as audit
from app.catalog import models as catalog
from app.identity import models as identity
from app.knowledge import models as knowledge
from app.tickets import models as tickets

__all__ = ["attachments", "audit", "catalog", "identity", "knowledge", "tickets"]
