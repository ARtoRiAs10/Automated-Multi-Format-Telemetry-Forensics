"""API-key authentication and role-based access control.

Set API_KEYS to a JSON object (preferred) or comma-separated key:role pairs:
    API_KEYS='{"dev-admin":"admin","analyst":"analyst"}'
    API_KEYS='dev-admin:admin,analyst:analyst'

When no keys are configured the platform runs in local/air-gapped development
mode and grants the admin role. Set AUTH_REQUIRED=true to fail closed.
"""
from __future__ import annotations

import json
import os
from typing import Any

from fastapi import HTTPException, Request

from app.config import settings

ROLE_LEVEL = {"viewer": 1, "analyst": 2, "maintainer": 3, "admin": 4}


def _load_keys() -> dict[str, str]:
    raw = settings()["api_keys"].strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
    except json.JSONDecodeError:
        pass
    keys: dict[str, str] = {}
    for pair in raw.split(","):
        if ":" in pair:
            key, role = pair.split(":", 1)
            keys[key.strip()] = role.strip()
    return keys


def auth_enabled() -> bool:
    return bool(_load_keys()) or settings()["auth_required"]


def actor_from_request(request: Request) -> dict[str, Any]:
    keys = _load_keys()
    if not keys and not settings()["auth_required"]:
        return {"name": "local", "role": "admin", "auth": False}
    supplied = request.headers.get("x-api-key", "")
    if not supplied:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
    if not supplied:
        raise HTTPException(status_code=401, detail="missing API key")
    role = keys.get(supplied)
    if role is None:
        raise HTTPException(status_code=401, detail="invalid API key")
    if role not in ROLE_LEVEL:
        raise HTTPException(status_code=403, detail=f"unknown role: {role}")
    return {"name": f"key:{supplied[:8]}", "role": role, "auth": True}


def require_roles(*roles: str):
    allowed = min(ROLE_LEVEL[role] for role in roles) if roles else 1

    def dependency(request: Request) -> dict[str, Any]:
        actor = actor_from_request(request)
        if ROLE_LEVEL[actor["role"]] < allowed:
            raise HTTPException(status_code=403, detail=f"role '{actor['role']}' is not permitted")
        return actor

    return dependency