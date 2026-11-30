"""Deterministic policy for incident intake and triage."""

from typing import Literal

Rating = Literal["low", "medium", "high"]
Priority = Literal[1, 2, 3, 4]
IncidentStatus = Literal["new", "triaged", "assigned", "resolved"]

_PRIORITIES: dict[Rating, dict[Rating, Priority]] = {
    "high": {"high": 1, "medium": 2, "low": 3},
    "medium": {"high": 2, "medium": 3, "low": 4},
    "low": {"high": 3, "medium": 4, "low": 4},
}


def triage_priority(impact: Rating, urgency: Rating) -> Priority:
    return _PRIORITIES[impact][urgency]


TICKET_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004"
    "\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)
