"""OIDC JWT verification for standalone Sunholo `auth-server` realms (ID-5 / ID-6).

Verifies Bearer JWTs issued by `OIDC_ISSUER` against `${OIDC_ISSUER}/api/auth/jwks`
(cached via PyJWT's `PyJWKClient`), resolves `(iss, sub)` through Firestore
`identity_links/{sha256(iss + "\\0" + sub)}`, and returns the same `User` model
that `firebase_auth.py` returns so all downstream routes and permission checks
work seamlessly in coexistence mode.

No PII (email or raw token) is logged on success or failure.
"""

from __future__ import annotations

import hashlib
import logging
import os
from typing import Any

import jwt
from fastapi import HTTPException, Request

from auth.access_context import build_access_context
from auth.access_tiers import DEFAULT_ACCESS_TIER, VALID_ACCESS_TIERS
from auth.firebase_auth import User, _extract_domain
from db.firestore import get_document

logger = logging.getLogger(__name__)

AUTH_MODE = "oidc"
_IDENTITY_LINKS_COLLECTION = "identity_links"
_ALLOWED_ALGORITHMS = ["RS256", "RS384", "RS512", "ES256", "ES384", "EdDSA"]
_JWKS_CACHE_TTL_SECONDS = 300
_CLOCK_SKEW_SECONDS = 60

_jwks_clients: dict[str, jwt.PyJWKClient] = {}


def get_configured_oidc_issuer() -> str:
    """Return the normalized `OIDC_ISSUER` origin (no trailing slash), or `""`."""
    return os.environ.get("OIDC_ISSUER", "").strip().rstrip("/")


def get_configured_oidc_audience() -> str:
    """Return optional expected `aud` (`OIDC_AUDIENCE` or `AUTH_CLIENT_ID`), or `""`."""
    return (os.environ.get("OIDC_AUDIENCE") or os.environ.get("AUTH_CLIENT_ID") or "").strip()


def identity_link_id(iss: str, sub: str) -> str:
    """Deterministic Firestore document ID for `(iss, sub)`. Never keys on email."""
    return hashlib.sha256(f"{iss}\x00{sub}".encode()).hexdigest()


def default_actor_uid(iss: str, sub: str) -> str:
    """Fallback actorUid matching `frontend/src/lib/oidc/store.ts::defaultActorUid`."""
    return f"oidc_{identity_link_id(iss, sub)[:24]}"


def _get_jwks_client(issuer: str) -> jwt.PyJWKClient:
    client = _jwks_clients.get(issuer)
    if client is None:
        jwks_url = f"{issuer}/api/auth/jwks"
        client = jwt.PyJWKClient(jwks_url, lifespan=_JWKS_CACHE_TTL_SECONDS)
        _jwks_clients[issuer] = client
    return client


def clear_jwks_cache() -> None:
    """Clear cached JWKS clients (for tests)."""
    _jwks_clients.clear()


def verify_oidc_token(token: str, *, issuer: str | None = None, audience: str | None = None) -> dict[str, Any]:
    """Verify an OIDC JWT against `${issuer}/api/auth/jwks` and return its claims."""
    expected_issuer = (issuer if issuer is not None else get_configured_oidc_issuer()).rstrip("/")
    if not expected_issuer:
        raise ValueError("OIDC_ISSUER is not configured")

    expected_audience = audience if audience is not None else get_configured_oidc_audience()
    jwks_client = _get_jwks_client(expected_issuer)
    signing_key = jwks_client.get_signing_key_from_jwt(token)

    decode_kwargs: dict[str, Any] = {
        "algorithms": _ALLOWED_ALGORITHMS,
        "issuer": expected_issuer,
        "leeway": _CLOCK_SKEW_SECONDS,
        "options": {
            "verify_aud": bool(expected_audience),
            "require": ["sub", "iss", "exp", "iat"],
        },
    }
    if expected_audience:
        decode_kwargs["audience"] = expected_audience

    decoded = jwt.decode(token, signing_key.key, **decode_kwargs)
    if not isinstance(decoded.get("sub"), str) or not decoded["sub"]:
        raise jwt.InvalidTokenError("Token missing sub")
    return decoded


def _resolve_identity_link(iss: str, sub: str) -> dict[str, Any] | None:
    try:
        return get_document(_IDENTITY_LINKS_COLLECTION, identity_link_id(iss, sub))
    except Exception:
        logger.warning("oidc: failed reading identity_links; falling back to deterministic uid")
        return None


def _resolve_access_tier(email: str) -> str:
    if not email:
        return DEFAULT_ACCESS_TIER
    try:
        from db.teacher_access import resolve_tier

        tier = resolve_tier(email)
        return tier if tier in VALID_ACCESS_TIERS else DEFAULT_ACCESS_TIER
    except Exception:
        logger.warning("oidc: teacher_access lookup failed; defaulting to visitor")
        return DEFAULT_ACCESS_TIER


def user_from_oidc_claims(decoded: dict[str, Any]) -> User:
    """Build a `User` from verified OIDC JWT claims + Firestore `identity_links`."""
    iss = str(decoded["iss"]).rstrip("/")
    sub = str(decoded["sub"])
    link = _resolve_identity_link(iss, sub) or {}

    actor_uid = str(link.get("actorUid") or default_actor_uid(iss, sub))
    email = str(decoded.get("email") or link.get("email") or "")

    raw_tags = link.get("groupTags") or []
    group_tags = frozenset(str(t) for t in raw_tags) | {"role:teacher"}
    is_researcher = link.get("isResearcher") is True
    if is_researcher:
        group_tags = group_tags | {"role:researcher"}
    is_programme_admin = link.get("isProgrammeAdmin") is True

    return User(
        uid=actor_uid,
        email=email,
        domain=_extract_domain(email),
        group_tags=group_tags,
        auth_mode=AUTH_MODE,
        is_teacher=True,
        is_researcher=is_researcher,
        is_programme_admin=is_programme_admin,
        access_tier=_resolve_access_tier(email),
    )


async def oidc_get_current_user(request: Request, token: str) -> User:
    """Verify an OIDC Bearer token and stash `AccessContext` on `request.state`."""
    try:
        decoded = verify_oidc_token(token)
    except jwt.ExpiredSignatureError as exc:
        logger.info("auth: rejected expired OIDC token")
        raise HTTPException(status_code=401, detail="Token expired") from exc
    except Exception as exc:
        logger.info("auth: rejected invalid OIDC token (%s)", type(exc).__name__)
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    user = user_from_oidc_claims(decoded)
    request.state.access = build_access_context(user)
    logger.info("auth: oidc uid=%s", user.uid)
    return user


__all__ = [
    "AUTH_MODE",
    "clear_jwks_cache",
    "default_actor_uid",
    "get_configured_oidc_audience",
    "get_configured_oidc_issuer",
    "identity_link_id",
    "oidc_get_current_user",
    "user_from_oidc_claims",
    "verify_oidc_token",
]
