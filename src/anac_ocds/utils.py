"""Shared utility helpers."""

from __future__ import annotations


def safe_get(obj: dict | None, *keys: str, default=None):
    """Traverse nested dicts safely, returning default if any key is missing."""
    current = obj
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return current if current is not None else default


def find_party(parties: list[dict], role: str) -> dict | None:
    """Return the first party matching the given role.

    Handles both list roles (OCDS standard) and string roles (ANAC API variant).
    """
    for party in parties or []:
        roles = party.get("roles") or []
        if isinstance(roles, str):
            if role in roles:
                return party
        elif role in roles:
            return party
    return None


def find_all_parties(parties: list[dict], role: str) -> list[dict]:
    """Return all parties matching the given role."""
    result = []
    for party in parties or []:
        roles = party.get("roles") or []
        if isinstance(roles, str):
            if role in roles:
                result.append(party)
        elif role in roles:
            result.append(party)
    return result
