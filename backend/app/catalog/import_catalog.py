"""Load the reviewed service catalog and append changed form definitions."""

import argparse
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.catalog.models import CatalogForm, CatalogService
from app.core.config import load_migration_settings

SOURCE = Path(__file__).with_name("services.json")
DRAFT = "https://json-schema.org/draft/2020-12/schema"
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)]
FieldId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-zA-Z0-9]{0,63}$")]
Label = Annotated[str, StringConstraints(min_length=1, max_length=160)]
Copy = Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class SourceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Condition(SourceModel):
    field: FieldId
    value: Label


class SourceField(SourceModel):
    id: FieldId
    label: Label
    type: Literal["text", "date", "select"]
    options: list[Label] = Field(default_factory=list, max_length=30)
    required: bool = False
    requiredWhen: Condition | None = None

    @model_validator(mode="after")
    def check_options(self) -> SourceField:
        if (self.type == "select") != bool(self.options) or len(set(self.options)) != len(
            self.options
        ):
            raise ValueError("Select fields require distinct choices.")
        return self


class SourceService(SourceModel):
    id: Slug
    title: Label
    category: Label
    description: Copy
    details: Copy
    criteria: Copy
    preparation: list[Copy] = Field(min_length=1, max_length=10)
    processingEstimate: Label
    field: Label
    hint: Copy
    fields: list[SourceField] = Field(max_length=30)

    @model_validator(mode="after")
    def check_fields(self) -> SourceService:
        fields = {field.id: field for field in self.fields}
        if len(fields) != len(self.fields) or {"item", "justification"} & fields.keys():
            raise ValueError("Duplicate or reserved field identifier.")
        for field in self.fields:
            if condition := field.requiredWhen:
                target = fields.get(condition.field)
                if (
                    target is None
                    or target.id == field.id
                    or target.type != "select"
                    or condition.value not in target.options
                ):
                    raise ValueError("A conditional requirement must reference a select choice.")
        return self


def form_definition(service: SourceService) -> dict[str, Any]:
    properties: dict[str, dict[str, Any]] = {
        "item": {"title": service.field, "type": "string", "minLength": 1, "maxLength": 120},
    }
    required = ["item", "justification"]
    rules: list[dict[str, Any]] = []
    for field in service.fields:
        schema: dict[str, Any] = {"title": field.label, "type": "string", "minLength": 1}
        if field.type == "select":
            schema["enum"] = field.options
        elif field.type == "date":
            schema["format"] = "date"
        else:
            schema["maxLength"] = 120
        properties[field.id] = schema
        if field.required:
            required.append(field.id)
        if condition := field.requiredWhen:
            rules.append(
                {
                    "if": {
                        "properties": {condition.field: {"const": condition.value}},
                        "required": [condition.field],
                    },
                    "then": {"required": [field.id]},
                }
            )
    properties["justification"] = {
        "title": "Business justification",
        "description": service.hint,
        "type": "string",
        "minLength": 1,
        "maxLength": 2000,
        "x-widget": "textarea",
    }
    definition: dict[str, Any] = {
        "$schema": DRAFT,
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": required,
        "x-field-order": list(properties),
    }
    if rules:
        definition["allOf"] = rules
    return definition


def import_catalog(session: Session, source: Path = SOURCE) -> int:
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not 1 <= len(raw) <= 200:
        raise ValueError("Catalog source must contain 1–200 services.")
    services = [SourceService.model_validate(item) for item in raw]
    if len({service.id for service in services}) != len(services):
        raise ValueError("Duplicate catalog service slug.")

    session.execute(text("SELECT pg_advisory_xact_lock(8230715)"))
    changed_forms = 0
    for source_service in services:
        service = session.get(CatalogService, source_service.id)
        if service is None:
            service = CatalogService(slug=source_service.id)
            session.add(service)
        service.title = source_service.title
        service.category = source_service.category
        service.description = source_service.description
        service.details = source_service.details
        service.criteria = source_service.criteria
        service.preparation = source_service.preparation
        service.processing_estimate = source_service.processingEstimate
        session.flush()
        current = session.scalar(
            select(CatalogForm)
            .where(CatalogForm.service_slug == service.slug)
            .order_by(CatalogForm.version.desc())
            .limit(1)
        )
        definition = form_definition(source_service)
        if current is None or current.definition != definition:
            session.add(
                CatalogForm(
                    service_slug=service.slug,
                    version=current.version + 1 if current else 1,
                    definition=definition,
                )
            )
            changed_forms += 1
    return changed_forms


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    config = load_migration_settings()
    if config.db_user != "desk_migrator":
        parser.error("Use the migration role for a catalog import.")
    engine = create_engine(config.database_url(config.db_user), hide_parameters=True)
    try:
        with Session(engine) as session, session.begin():
            changed = import_catalog(session, args.source)
    finally:
        engine.dispose()
    print(f"Imported catalog with {changed} new form version(s).")


if __name__ == "__main__":
    main()
