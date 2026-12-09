"""Unit tests for backend OIDC JWT verification and coexistence dispatch (ID-5 / ID-6)."""

from __future__ import annotations

import time
from types import SimpleNamespace
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request

from auth import get_current_user
from auth.oidc_auth import (
    clear_jwks_cache,
    default_actor_uid,
    identity_link_id,
    oidc_get_current_user,
    verify_oidc_token,
)
from protocols.teacher_bootstrap_routes import _reconcile_access_tier

TEST_ISSUER = "https://aipla.auth-dev.sunholo.com"
TEST_AUDIENCE = "aipla-web"


def _make_request(headers: dict[str, str] | None = None) -> Request:
    raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw_headers})


@pytest.fixture(scope="module")
def rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def _sign_oidc_jwt(private_key, **overrides) -> str:
    now = int(time.time())
    payload = {
        "iss": TEST_ISSUER,
        "sub": "oidc-user-123",
        "aud": TEST_AUDIENCE,
        "iat": now,
        "exp": now + 300,
        "email": "teacher@example.test",
        "name": "Smoke Teacher",
    }
    payload.update(overrides)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "key-1"})


@pytest.fixture(autouse=True)
def _reset_oidc_env(monkeypatch: pytest.MonkeyPatch):
    clear_jwks_cache()
    monkeypatch.setenv("OIDC_ISSUER", TEST_ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", TEST_AUDIENCE)
    monkeypatch.delenv("LOCAL_MODE", raising=False)
    yield
    clear_jwks_cache()


async def test_oidc_token_resolves_linked_actor_and_roles(rsa_keypair) -> None:
    private_key, public_key = rsa_keypair
    token = _sign_oidc_jwt(private_key)
    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key))
    link_doc = {
        "actorUid": "existing-firebase-uid-99",
        "iss": TEST_ISSUER,
        "sub": "oidc-user-123",
        "isResearcher": True,
        "isProgrammeAdmin": True,
        "groupTags": ["cohort-a"],
    }

    with (
        patch("auth.oidc_auth._get_jwks_client", return_value=fake_jwks),
        patch("auth.oidc_auth.get_document", return_value=link_doc) as mock_get_doc,
        patch("db.teacher_access.resolve_tier", return_value="pilot"),
    ):
        req = _make_request({"Authorization": f"Bearer {token}"})
        user = await get_current_user(req)

    mock_get_doc.assert_called_once_with("identity_links", identity_link_id(TEST_ISSUER, "oidc-user-123"))
    assert user.uid == "existing-firebase-uid-99"
    assert user.email == "teacher@example.test"
    assert user.domain == "example.test"
    assert user.auth_mode == "oidc"
    assert user.is_teacher is True
    assert user.is_researcher is True
    assert user.is_programme_admin is True
    assert user.access_tier == "pilot"
    assert {"cohort-a", "role:teacher", "role:researcher"} <= user.group_tags


async def test_oidc_token_falls_back_to_deterministic_actor_uid_when_unlinked(rsa_keypair) -> None:
    private_key, public_key = rsa_keypair
    token = _sign_oidc_jwt(private_key)
    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key))

    with (
        patch("auth.oidc_auth._get_jwks_client", return_value=fake_jwks),
        patch("auth.oidc_auth.get_document", return_value=None),
        patch("db.teacher_access.resolve_tier", return_value="visitor"),
    ):
        user = await oidc_get_current_user(_make_request(), token)

    assert user.uid == default_actor_uid(TEST_ISSUER, "oidc-user-123")
    assert user.access_tier == "visitor"
    assert user.is_teacher is True


async def test_expired_oidc_token_returns_401_without_firebase_fallback(rsa_keypair) -> None:
    private_key, public_key = rsa_keypair
    now = int(time.time())
    token = _sign_oidc_jwt(private_key, iat=now - 600, exp=now - 120)
    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key))

    with (
        patch("auth.oidc_auth._get_jwks_client", return_value=fake_jwks),
        patch("auth._firebase_get_current_user") as mock_fb,
        pytest.raises(HTTPException) as exc,
    ):
        await get_current_user(_make_request({"Authorization": f"Bearer {token}"}))

    assert exc.value.status_code == 401
    assert exc.value.detail == "Token expired"
    mock_fb.assert_not_called()


def test_wrong_audience_rejected(rsa_keypair) -> None:
    private_key, public_key = rsa_keypair
    token = _sign_oidc_jwt(private_key, aud="other-client")
    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key))

    with (
        patch("auth.oidc_auth._get_jwks_client", return_value=fake_jwks),
        pytest.raises(jwt.InvalidAudienceError),
    ):
        verify_oidc_token(token)


async def test_firebase_token_still_dispatches_to_firebase_verifier(rsa_keypair) -> None:
    private_key, _ = rsa_keypair
    fb_shaped_token = _sign_oidc_jwt(private_key, iss="https://securetoken.google.com/aipla-dev-2026")

    with (
        patch("auth.oidc_get_current_user") as mock_oidc,
        patch("auth._firebase_get_current_user") as mock_fb,
    ):
        from auth.firebase_auth import User

        mock_fb.return_value = User(uid="fb-uid", email="fb@example.test", is_teacher=True)
        user = await get_current_user(_make_request({"Authorization": f"Bearer {fb_shaped_token}"}))

    assert user.uid == "fb-uid"
    mock_oidc.assert_not_called()
    mock_fb.assert_awaited_once()


def test_bootstrap_reconcile_skips_firebase_claim_write_for_oidc_user() -> None:
    from auth.firebase_auth import User

    oidc_user = User(
        uid="oidc_abc123",
        email="teacher@example.test",
        auth_mode="oidc",
        is_teacher=True,
        access_tier="visitor",
    )
    with (
        patch("protocols.teacher_bootstrap_routes.resolve_tier", return_value="pilot"),
        patch("protocols.teacher_bootstrap_routes.stamp_uid") as mock_stamp,
        patch("protocols.teacher_bootstrap_routes.fb_auth.get_user") as mock_fb_get,
    ):
        effective, changed = _reconcile_access_tier(oidc_user)

    assert effective == "pilot"
    assert changed is False
    mock_stamp.assert_called_once_with("teacher@example.test", "oidc_abc123")
    mock_fb_get.assert_not_called()


async def test_firebase_only_dependency_also_accepts_oidc_teacher_tokens(rsa_keypair) -> None:
    """Teacher/researcher routes importing `auth.firebase_auth.get_current_user` directly
    (e.g. /api/tutors, /api/teacher/prefs) must accept OIDC teacher tokens in coexistence mode."""
    from auth.firebase_auth import get_current_user as fb_get_current_user

    private_key, public_key = rsa_keypair
    token = _sign_oidc_jwt(private_key)
    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=public_key))

    with (
        patch("auth.oidc_auth._get_jwks_client", return_value=fake_jwks),
        patch("auth.oidc_auth.get_document", return_value=None),
        patch("db.teacher_access.resolve_tier", return_value="visitor"),
    ):
        user = await fb_get_current_user(_make_request({"Authorization": f"Bearer {token}"}))

    assert user.auth_mode == "oidc"
    assert user.is_teacher is True
    assert user.email == "teacher@example.test"
