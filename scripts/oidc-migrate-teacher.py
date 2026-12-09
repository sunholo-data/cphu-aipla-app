#!/usr/bin/env python3
"""Invite/migrate AIPLA teachers onto standalone `auth-server` (ID-5 / ID-6).

Run with the backend virtualenv (already has firebase-admin, firestore, httpx):
    backend/.venv/bin/python scripts/oidc-migrate-teacher.py --env dev invite teacher@school.dk --name "Anne"
    backend/.venv/bin/python scripts/oidc-migrate-teacher.py --env dev outbox
    backend/.venv/bin/python scripts/oidc-migrate-teacher.py --env dev users
    backend/.venv/bin/python scripts/oidc-migrate-teacher.py --env dev deactivate <oidc-user-id>

When inviting an email that already exists in Firebase Auth on the target AIPLA
project, this script automatically attaches their Firebase `uid` as
`payload.actorUid` along with their `isResearcher`, `isProgrammeAdmin`,
`groupTags`, and `teacher_access` tier. When the teacher accepts the invite,
`/api/oidc/invite` writes `identity_links` pointing at that `actorUid`, so all
their existing classes, activities, and roles carry over with zero data loss.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
from typing import Any
from urllib.parse import quote

import firebase_admin
import httpx
from firebase_admin import auth as fb_auth
from google.cloud import firestore

ENV_DEFAULTS: dict[str, dict[str, str]] = {
    "dev": {
        "aipla_project": "aipla-dev-2026",
        "auth_project": "sunholo-auth-dev",
        "issuer": "https://aipla.auth-dev.sunholo.com",
        "client_id": "aipla-web",
        "client_secret_name": "aipla-client",
    },
    "test": {
        "aipla_project": "aipla-test-2026",
        "auth_project": "sunholo-auth",
        "issuer": "https://aipla-test.auth.sunholo.com",
        "client_id": "aipla-web",
        "client_secret_name": "aipla-test-client-aipla-web",
    },
    "prod": {
        "aipla_project": "aipla-prod-2026",
        "auth_project": "sunholo-auth",
        "issuer": "https://aipla.auth.sunholo.com",
        "client_id": "aipla-web",
        "client_secret_name": "aipla-client-aipla-web",
    },
}


def _read_client_secret(auth_project: str, secret_name: str) -> str:
    from_env = os.environ.get("AUTH_CLIENT_SECRET", "").strip()
    if from_env:
        return from_env
    res = subprocess.run(
        [
            "gcloud",
            "secrets",
            "versions",
            "access",
            "latest",
            f"--secret={secret_name}",
            f"--project={auth_project}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _get_admin_token(issuer: str, client_id: str, client_secret: str, scope: str) -> str:
    basic = base64.b64encode(f"{quote(client_id, safe='')}:{quote(client_secret, safe='')}".encode()).decode()
    with httpx.Client(timeout=15.0) as client:
        disc = client.get(f"{issuer}/.well-known/openid-configuration")
        disc.raise_for_status()
        token_endpoint = disc.json()["token_endpoint"]
        resp = client.post(
            token_endpoint,
            headers={
                "authorization": f"Basic {basic}",
                "content-type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials", "scope": scope},
        )
        resp.raise_for_status()
        return str(resp.json()["access_token"])


def _admin_request(
    issuer: str,
    client_id: str,
    client_secret: str,
    scope: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    token = _get_admin_token(issuer, client_id, client_secret, scope)
    with httpx.Client(timeout=15.0) as client:
        resp = client.request(
            method,
            f"{issuer}/api/admin{path}",
            headers={"authorization": f"Bearer {token}"},
            json=body,
        )
        if not resp.is_success:
            raise SystemExit(f"Admin API {method} {path} failed ({resp.status_code}): {resp.text}")
        return resp.json()


def _lookup_existing_teacher(aipla_project: str, email: str) -> dict[str, Any]:
    """Read existing Firebase Auth user + Firestore teacher_access row if present."""
    if not firebase_admin._apps:
        firebase_admin.initialize_app(options={"projectId": aipla_project})

    payload: dict[str, Any] = {}
    try:
        fb_user = fb_auth.get_user_by_email(email)
        claims = fb_user.custom_claims or {}
        payload["actorUid"] = fb_user.uid
        if claims.get("role") == "researcher":
            payload["isResearcher"] = True
        if claims.get("programmeAdmin") is True:
            payload["isProgrammeAdmin"] = True
        group_tags = claims.get("groupTags")
        if isinstance(group_tags, list) and group_tags:
            payload["groupTags"] = [str(t) for t in group_tags]
    except fb_auth.UserNotFoundError:
        pass

    db = firestore.Client(project=aipla_project)
    snap = db.collection("teacher_access").document(email.strip().lower()).get()
    if snap.exists:
        data = snap.to_dict() or {}
        if data.get("tier") == "pilot":
            payload["accessTier"] = "pilot"
            if isinstance(data.get("monthlyCapUsd"), (int, float)):
                payload["monthlyCapUsd"] = float(data["monthlyCapUsd"])

    return payload


def cmd_invite(args: argparse.Namespace, cfg: dict[str, str]) -> None:
    email = args.email.strip().lower()
    payload = _lookup_existing_teacher(cfg["aipla_project"], email)
    if args.pilot_cap is not None:
        payload["accessTier"] = "pilot"
        payload["monthlyCapUsd"] = float(args.pilot_cap)

    invite_body = {
        "email": email,
        "name": args.name,
        "locale": args.locale,
        "payload": payload,
    }
    if args.dry_run:
        print("DRY RUN — would POST /api/admin/invites:")
        print(json.dumps(invite_body, indent=2))
        return

    secret = _read_client_secret(cfg["auth_project"], cfg["client_secret_name"])
    created = _admin_request(
        cfg["issuer"],
        cfg["client_id"],
        secret,
        "invites:write",
        "POST",
        "/invites",
        invite_body,
    )
    print(f"Invite created: id={created.get('id')} email={email} state={created.get('state')}")
    if "actorUid" in payload:
        print(f"  Linked existing Firebase actorUid={payload['actorUid']} (preserves classes & roles)")
    else:
        print("  New teacher (no existing Firebase account found)")
    if cfg["aipla_project"] == "aipla-dev-2026":
        print("  Tip: run `outbox` to read the invite link from Firestore oidc_dev_mail_outbox.")


def cmd_outbox(args: argparse.Namespace, cfg: dict[str, str]) -> None:
    db = firestore.Client(project=cfg["aipla_project"])
    docs = (
        db.collection("oidc_dev_mail_outbox")
        .order_by("receivedAt", direction=firestore.Query.DESCENDING)
        .limit(args.limit)
        .stream()
    )
    count = 0
    for doc in docs:
        count += 1
        d = doc.to_dict() or {}
        print(f"[{d.get('receivedAt', '?')}] template={d.get('template')} to={d.get('to')}")
        print(f"  link: {d.get('link')}")
    if count == 0:
        print("(oidc_dev_mail_outbox is empty)")


def cmd_users(args: argparse.Namespace, cfg: dict[str, str]) -> None:
    secret = _read_client_secret(cfg["auth_project"], cfg["client_secret_name"])
    suffix = f"?q={quote(args.q)}" if args.q else ""
    data = _admin_request(cfg["issuer"], cfg["client_id"], secret, "users:read", "GET", f"/users{suffix}")
    for u in data.get("users", []):
        status = "DEACTIVATED" if u.get("deactivatedAt") else "active"
        print(f"{u.get('id')}  {u.get('email')}  status={status}  sessions={u.get('activeSessions', 0)}")


def cmd_toggle_user(args: argparse.Namespace, cfg: dict[str, str], action: str) -> None:
    secret = _read_client_secret(cfg["auth_project"], cfg["client_secret_name"])
    result = _admin_request(
        cfg["issuer"],
        cfg["client_id"],
        secret,
        "users:deactivate",
        "POST",
        f"/users/{quote(args.user_id, safe='')}/{action}",
    )
    print(json.dumps(result, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="AIPLA OIDC teacher migration & admin helper")
    parser.add_argument("--env", choices=["dev", "test", "prod"], default="dev")
    parser.add_argument("--issuer", default=None, help="Override OIDC issuer URL")
    parser.add_argument("--secret-name", default=None, help="Override Secret Manager client secret name")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_inv = sub.add_parser("invite", help="Create an OIDC invite (auto-links existing Firebase UID/roles)")
    p_inv.add_argument("email")
    p_inv.add_argument("--name", required=True, help="Teacher display name")
    p_inv.add_argument("--locale", default="da", help="Invite locale (da or en)")
    p_inv.add_argument("--pilot-cap", type=float, default=None, help="Grant pilot tier with monthly USD cap")
    p_inv.add_argument("--dry-run", action="store_true", help="Print invite payload without sending")

    p_out = sub.add_parser("outbox", help="Read recent dev mail outbox entries from Firestore")
    p_out.add_argument("--limit", type=int, default=10)

    p_usr = sub.add_parser("users", help="List users in the auth-server realm")
    p_usr.add_argument("--q", default="", help="Optional search filter")

    p_deact = sub.add_parser("deactivate", help="Deactivate an OIDC user (triggers back-channel logout)")
    p_deact.add_argument("user_id")

    p_react = sub.add_parser("reactivate", help="Reactivate a deactivated OIDC user")
    p_react.add_argument("user_id")

    args = parser.parse_args()
    cfg = dict(ENV_DEFAULTS[args.env])
    if args.issuer:
        cfg["issuer"] = args.issuer.rstrip("/")
    if args.secret_name:
        cfg["client_secret_name"] = args.secret_name

    if args.cmd == "invite":
        cmd_invite(args, cfg)
    elif args.cmd == "outbox":
        cmd_outbox(args, cfg)
    elif args.cmd == "users":
        cmd_users(args, cfg)
    elif args.cmd == "deactivate":
        cmd_toggle_user(args, cfg, "deactivate")
    elif args.cmd == "reactivate":
        cmd_toggle_user(args, cfg, "reactivate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
