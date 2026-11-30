"""Validate answers against the restricted schema emitted by the catalog importer."""

from datetime import date
from typing import Any

from app.tickets.domain import TICKET_WHITESPACE


def validate_answers(definition: dict[str, Any], answers: dict[str, str]) -> dict[str, str]:
    fields = definition["properties"]
    if answers.keys() - fields.keys():
        raise ValueError("Unknown request field.")
    cleaned: dict[str, str] = {}
    for name, raw in answers.items():
        value = raw.strip(TICKET_WHITESPACE)
        if not value:
            continue
        field = fields[name]
        if (
            not field.get("minLength", 0) <= len(value) <= field.get("maxLength", 4000)
            or any(not char.isprintable() and char not in "\t\r\n" for char in value)
            or ("enum" in field and value not in field["enum"])
        ):
            raise ValueError("Invalid request value.")
        if field.get("format") == "date" and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Invalid request date.")
        cleaned[name] = value
    required = set(definition["required"])
    for rule in definition.get("allOf", []):
        if all(
            cleaned.get(field) == spec["const"] for field, spec in rule["if"]["properties"].items()
        ):
            required.update(rule["then"]["required"])
    if required - cleaned.keys():
        raise ValueError("Required request fields are missing.")
    return cleaned
