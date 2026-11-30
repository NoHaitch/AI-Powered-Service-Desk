"""Boundary types for the accepted incident contract, independent of ORM models."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.tickets.domain import TICKET_WHITESPACE, Rating


def _trim(value: object) -> object:
    if not isinstance(value, str):
        return value
    if "\x00" in value:
        raise ValueError("Incident text contains an unsupported character.")
    value.encode("utf-8")
    return value.strip(TICKET_WHITESPACE)


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    summary: Annotated[str, Field(min_length=1, max_length=120), BeforeValidator(_trim)]
    description: Annotated[str, Field(min_length=1, max_length=4000), BeforeValidator(_trim)]
    prompt_review: bool = False
    attachment_ids: list[Annotated[UUID, Field(strict=False)]] = Field(
        default_factory=list, max_length=100
    )


class IncidentTriage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    impact: Rating
    urgency: Rating
    expected_revision: Annotated[int, Field(gt=0, le=2_147_483_647)] | None = None


class IncidentClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expected_revision: Annotated[int, Field(gt=0, le=2_147_483_647)]


class IncidentResolution(IncidentClaim):
    summary: Annotated[str, Field(min_length=1, max_length=4000), BeforeValidator(_trim)]
