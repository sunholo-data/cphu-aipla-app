"""FastAPI routes for the anonymous group-ID auth flow (sprint 2.11, M2).

Four endpoints:
  - POST   /api/auth/group/create     teacher-only (Firebase auth required)
  - POST   /api/auth/group/join       anonymous; rate-limited per IP
  - DELETE /api/auth/group/{id}       teacher-only; creator-match required
  - GET    /api/auth/group/{id}       metadata only (no member list)

Status-code map (mirrors the M1 seven-gate matrix):
  gate 1: 422  Pydantic body schema rejection
  gate 2: 401  unknown group_id
  gate 3: 401  expired group
  gate 4: 401  revoked group
  gate 5: 429  rate-limit exceeded (Retry-After header included)
  gate 6: 503  per-group concurrent-session cap exceeded
  gate 7: 200  happy path with token + uid + expires_at

DELETE produces:
  204  on success
  403  caller is not the group's creator
  404  group never existed (or was already deleted)

GET produces:
  200  with {group_id, title, expires_at, max_concurrent_sessions}
  404  unknown group_id (revoked OR never existed — privacy: don't leak the difference)
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from auth.group_id_auth import (
    DEFAULT_GROUP_CODE_TTL_DAYS,
    GroupExpired,
    GroupNotFound,
    GroupRecord,
    GroupRevoked,
    GroupSessionCapExceeded,
    InvalidGroupToken,
    create_group,
    delete_group,
    get_group,
    join_group,
    refresh_group_token,
)
from auth.group_rate_limit import RateLimitExceeded
from auth.join_code_typos import suggest_join_code
from db.group_sessions import get_active_session_for_group

if TYPE_CHECKING:
    from auth.firebase_auth import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth/group", tags=["anonymous-group-auth"])


# ─── Wire models ────────────────────────────────────────────────────────────


class CreateGroupRequest(BaseModel):
    """Body of POST /api/auth/group/create."""

    title: str = Field(min_length=1, max_length=200)
    skill_ids: list[str] = Field(min_length=1, max_length=50)
    ttl_days: int = Field(default=DEFAULT_GROUP_CODE_TTL_DAYS, ge=1, le=365)
    max_concurrent_sessions: int = Field(default=100, ge=1, le=10_000)

    model_config = {"extra": "forbid"}


class CreateGroupResponse(BaseModel):
    group_id: str
    expires_at: float
    join_url: str


class JoinGroupRequest(BaseModel):
    group_id: str = Field(min_length=1, max_length=64)

    model_config = {"extra": "forbid"}


class JoinGroupResponse(BaseModel):
    token: str
    uid: str
    expires_at: float
    # Group's permitted skills. Live-resolved from Class.lessons for
    # class-bound codes; falls back to stored GroupRecord.skill_ids for
    # unbound codes. Frontend uses this to scope the lesson list.
    skill_ids: list[str] = []
    # Session to resume (1.F). Null on the first join for a group; set on
    # re-joins while the session is active (< 30d and not teacher-reset).
    resumedSessionId: str | None = None
    # Class context for class-bound codes. Null for unbound groups.
    class_name: str | None = None
    class_id: str | None = None


class RefreshGroupRequest(BaseModel):
    """Body of POST /api/auth/group/refresh."""

    token: str = Field(min_length=1)

    model_config = {"extra": "forbid"}


class GroupMetadataResponse(BaseModel):
    group_id: str
    title: str
    expires_at: float
    max_concurrent_sessions: int


# ─── Helpers ────────────────────────────────────────────────────────────────


def _firebase_user() -> User:
    """Resolver for endpoints that require Firebase auth (teacher path).

    Imported lazily so this module can be loaded before the rest of the
    auth dispatcher wiring; the actual ``get_current_user`` is set on
    the route as a Depends below.
    """
    raise RuntimeError("placeholder — replaced at route registration time")


def _build_join_url(group_id: str, request: Request) -> str:
    """Produce a teacher-shareable join link. Trusts the X-Forwarded-Host
    if present (Cloud Run); falls back to the request URL's base."""
    base = request.headers.get("x-forwarded-host") or request.url.netloc
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{scheme}://{base}/group?code={group_id}"


def _client_ip(request: Request) -> str:
    """Best-effort caller IP. Cloud Run / load balancer set X-Forwarded-For."""
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        # First entry is the originating client per RFC 7239.
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ─── Endpoints ──────────────────────────────────────────────────────────────


def _resolve_firebase_user_dep():
    """Yield the configured Firebase-auth dependency.

    Indirected so tests can dependency_override(get_current_user) and
    have BOTH the routes module AND the main app pick up the override.
    """
    from auth import get_current_user

    return get_current_user


@router.post("/create", status_code=201, response_model=CreateGroupResponse)
async def create_group_endpoint(
    body: CreateGroupRequest,
    request: Request,
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> CreateGroupResponse:
    """Teacher creates a group. Requires Firebase auth."""
    rec = create_group(
        title=body.title,
        skill_ids=body.skill_ids,
        creator_uid=user.uid,
        ttl_days=body.ttl_days,
        max_concurrent_sessions=body.max_concurrent_sessions,
    )
    logger.info(
        "group_routes: created group=%s creator=%s ttl=%dd skills=%d",
        rec.group_id,
        user.uid,
        body.ttl_days,
        len(body.skill_ids),
    )
    return CreateGroupResponse(
        group_id=rec.group_id,
        expires_at=rec.expires_at,
        join_url=_build_join_url(rec.group_id, request),
    )


@router.post("/join", status_code=200, response_model=JoinGroupResponse)
async def join_group_endpoint(
    body: JoinGroupRequest,
    request: Request,
) -> JoinGroupResponse:
    """Anonymous join. No auth required; rate-limited per IP."""
    ip = _client_ip(request)
    try:
        result = join_group(body.group_id, client_ip=ip)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=f"rate limit exceeded; retry after {exc.retry_after_seconds}s",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except GroupSessionCapExceeded as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GroupExpired as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except (GroupRevoked, GroupNotFound):
        # Privacy: revoked and unknown get the SAME answer — including the same
        # chance of a suggestion. 1.1.151 F4: one deterministic word correction
        # of what was typed, offered only if it is a live code, costing a token
        # from the same per-IP bucket. The client asks "Mente du …?" and the
        # student confirms; it never auto-joins.
        suggestion = suggest_join_code(body.group_id, client_ip=ip)
        content: dict[str, str] = {"detail": "group not found or no longer active"}
        if suggestion:
            content["suggestion"] = suggestion
        return JSONResponse(status_code=401, content=content)  # type: ignore[return-value]
    except ValueError as exc:
        # Gate 1 fallback if Pydantic didn't catch — defensive
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JoinGroupResponse(
        token=result.token,
        uid=result.uid,
        expires_at=result.expires_at,
        skill_ids=list(result.skill_ids),
        # The NORMALISED code (1.1.151 F4) — "Kind-Kettle 86" resumes the same
        # session as "kind-kettle-86".
        resumedSessionId=get_active_session_for_group(result.group_id or body.group_id),
        class_name=result.class_name,
        class_id=result.class_id,
    )


@router.post("/refresh", status_code=200, response_model=JoinGroupResponse)
async def refresh_group_endpoint(body: RefreshGroupRequest) -> JoinGroupResponse:
    """Trade an existing (possibly expired) group token for a fresh one.

    Silent token renewal for long-lived anonymous sessions (a student who
    leaves a tab open across a laptop sleep). No Firebase auth: the presented
    token's signature is the credential. NOT rate-limited and does NOT consume
    a daily session-cap slot — it's the same member continuing the same shared
    group session, not a new join. See ``refresh_group_token`` for the gates.

    All failure modes are terminal (the caller must re-join with a code), so
    every one maps to 401 — the frontend treats a 401 here as "session ended".
    """
    try:
        result = refresh_group_token(body.token)
    except GroupExpired as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except (GroupRevoked, GroupNotFound) as exc:
        # Privacy: don't distinguish revoked from unknown in the client message.
        raise HTTPException(status_code=401, detail="group not found or no longer active") from exc
    except InvalidGroupToken as exc:
        raise HTTPException(status_code=401, detail="session token invalid; please re-join") from exc
    return JoinGroupResponse(
        token=result.token,
        uid=result.uid,
        expires_at=result.expires_at,
        skill_ids=list(result.skill_ids),
        resumedSessionId=get_active_session_for_group(result.group_id or body.group_id),
        class_name=result.class_name,
        class_id=result.class_id,
    )


class CurrentSkillsResponse(BaseModel):
    skill_ids: list[str]
    class_name: str | None = None
    class_id: str | None = None


@router.get("/my-skill-ids", response_model=CurrentSkillsResponse)
async def get_my_skill_ids(
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> CurrentSkillsResponse:
    """Return the current lesson list for the authenticated group member.

    Live-resolves the class's skills from its assigned activities (new model)
    so that teacher updates (add/remove activity) are visible to students
    immediately on the next ``/lessons`` page load, without requiring a re-join.
    404 if the caller is not a group-auth user (no group_id on their token).
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.classes import get_class, live_skill_ids_for_class
    from db.firestore import get_document

    anon_doc = get_document("anon_groups", user.group_id)
    if anon_doc:
        bound_class_id = anon_doc.get("classId")
        if bound_class_id:
            cls = get_class(bound_class_id)
            if cls and not cls.revoked:
                return CurrentSkillsResponse(
                    skill_ids=list(live_skill_ids_for_class(cls)),
                    class_name=cls.name,
                    class_id=cls.class_id,
                )
    # Unbound group — return empty (no lesson filter applied)
    return CurrentSkillsResponse(skill_ids=[], class_name=None, class_id=None)


class StudentActivitySummary(BaseModel):
    """One activity in a student's lesson list (ALS-1 M0). ``skill_id`` is the
    skill the activity runs — the frontend opens a chat for ``(skill_id,
    activity_id)``: the skill runs the agent, the activity selects the focus."""

    activity_id: str = Field(alias="activityId")
    skill_id: str = Field(alias="skillId")
    title: str = ""
    artefact_id: str | None = Field(default=None, alias="artefactId")
    workbench_type: str = Field(default="none", alias="workbenchType")
    # 1.1.108 M1 — lets the lesson picker speak the class's language when every
    # assigned activity shares one (and stay bilingual when they don't).
    language: str = "da"

    model_config = {"populate_by_name": True}


class CurrentActivitiesResponse(BaseModel):
    activities: list[StudentActivitySummary]
    class_name: str | None = None
    class_id: str | None = None


@router.get("/my-activities", response_model=CurrentActivitiesResponse)
async def get_my_activities(
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> CurrentActivitiesResponse:
    """Return the activity-keyed lesson list for the authenticated group member (ALS-1 M0).

    The activity-era replacement for ``my-skill-ids``: resolves the bound class,
    then loads each assigned ``Activity`` from ``Class.activity_ids``. Many concept
    activities can now share one skill — each carries a distinct ``activity_id``, so
    the collision that overwrote the second activity is gone. Live-resolves so a
    teacher's add/remove is visible on the next ``/lessons`` load without a re-join.
    404 if the caller is not a group-auth user.
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.activities import get_activity
    from db.classes import get_class
    from db.firestore import get_document

    anon_doc = get_document("anon_groups", user.group_id)
    if anon_doc:
        bound_class_id = anon_doc.get("classId")
        if bound_class_id:
            cls = get_class(bound_class_id)
            if cls and not cls.revoked:
                activities: list[StudentActivitySummary] = []
                for aid in cls.activity_ids:
                    a = get_activity(aid)
                    if a is None:
                        continue  # soft-deleted / dangling reference — skip silently
                    activities.append(
                        StudentActivitySummary(
                            activityId=a.activity_id,
                            skillId=a.skill_id,
                            title=a.title,
                            artefactId=a.artefact_id,
                            workbenchType=a.workbench_type,
                            language=a.language,
                        )
                    )
                # Rollout safety (ALS-1 M0) — ADDITIVE legacy fallback. A class not
                # yet backfilled keeps its lessons in cls.lessons; present any whose
                # skill isn't already represented by an assigned activity as a
                # synthetic activity (activityId == skillId, resolved via the legacy
                # composite path). Additive (not "only when empty") so creating a
                # NEW activity in an un-backfilled class can't make the old lessons
                # vanish. After backfill every lesson's skill is represented, so no
                # synthetic activity is ever produced.
                represented = {a.skill_id for a in activities}
                for skill_id in cls.lessons:
                    if skill_id not in represented:
                        activities.append(_lesson_as_activity(skill_id))
                        represented.add(skill_id)
                return CurrentActivitiesResponse(
                    activities=activities,
                    class_name=cls.name,
                    class_id=cls.class_id,
                )
    return CurrentActivitiesResponse(activities=[], class_name=None, class_id=None)


def _lesson_as_activity(skill_id: str) -> StudentActivitySummary:
    """Wrap a legacy ``Class.lessons`` skill id as a synthetic activity (the id IS
    the skill id, so the chat resolves it via the legacy composite path)."""
    from skills.skill_config import get_skill

    skill = get_skill(skill_id)
    title = (
        (getattr(skill, "display_name", "") if skill else "")
        or (getattr(skill, "name", "") if skill else "")
        or skill_id
    )
    return StudentActivitySummary(activityId=skill_id, skillId=skill_id, title=title)


class ActiveSessionResponse(BaseModel):
    """Live-resolved active ADK session for the caller's group (1.F)."""

    session_id: str | None = Field(default=None, alias="sessionId")

    model_config = {"populate_by_name": True}


@router.get("/active-session", response_model=ActiveSessionResponse)
async def get_active_session_endpoint(
    activity_id: str | None = Query(default=None, alias="activityId"),
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> ActiveSessionResponse:
    """Re-resolve the group's active session id for THIS activity, without a
    re-join (1.F fix, ALS-1 per-activity).

    The join response's ``resumedSessionId`` is frozen at join time — null on
    the first join (before any chat), and never refreshed afterward. So a
    student who joins, chats, then revisits in the same tab keeps reading a
    stale null and starts a blank session every time. The chat page calls this
    on load to resume THIS activity's live session (mapping written by
    ``/api/sessions/{id}/bootstrap``). ALS-1: scoped by ``activityId`` so a
    group's different activities each resume their own conversation instead of
    sharing one. Returns null when there's no active session for the activity
    (first ever, expired, or teacher-reset). 404 if not group-auth.
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    return ActiveSessionResponse(session_id=get_active_session_for_group(user.group_id, activity_id))


class GroupSessionRequest(BaseModel):
    """Body of ``POST /api/auth/group/session`` (1.1.145 M1)."""

    skill_id: str = Field(alias="skillId", min_length=1, max_length=128)
    # The ALS-1 activity (``act-…``). Absent / empty for a legacy lesson, which
    # is then scoped by its skill id (``group_sessions.scope_key``).
    activity_id: str | None = Field(default=None, alias="activityId", max_length=128)

    model_config = {"populate_by_name": True, "extra": "forbid"}


class GroupSessionResponse(BaseModel):
    session_id: str = Field(alias="sessionId")
    # True only for the call that minted it — the chat page greets on a created
    # session and restores workbench state on an existing one.
    created: bool

    model_config = {"populate_by_name": True}


@router.post("/session", response_model=GroupSessionResponse)
async def group_session_endpoint(
    body: GroupSessionRequest,
    request: Request,
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupSessionResponse:
    """THE shared session for this group on this activity — the server decides
    (1.1.145 D2).

    Returns the active session for ``(group, activity)`` or creates it, in a
    Firestore transaction, so every device that opens the activity — however
    simultaneously — lands on one ``session_id``. The chat page awaits this
    before it builds the agent; anonymous-group students no longer mint a
    session id on the client. On a create, the session index (stamped with its
    activity, M3) and the ADK session are made here too, so a workbench push
    before the first turn has somewhere to land — the job ``/bootstrap`` did.

    404 for a caller with no group (a teacher has their own session list); 403
    for a skill the caller cannot see.
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")

    from adk.agui import APP_NAME
    from adk.session import get_session_service
    from db.chat_sessions import create_session_index, get_session_index
    from db.group_sessions import get_or_create_active_session, scope_key
    from skills import skill_config

    skill = skill_config.get_skill(body.skill_id)
    if skill is None or not request.state.access.can_access(skill):
        # Same collapse as the bootstrap route: a missing skill reads as denied,
        # so skill ids cannot be enumerated.
        raise HTTPException(status_code=403, detail="Access denied")

    scope = scope_key(body.activity_id or None, body.skill_id)
    session_id, created = get_or_create_active_session(user.group_id, scope)

    if get_session_index(session_id) is None:
        create_session_index(
            session_id=session_id,
            skill_id=body.skill_id,
            owner_uid=user.uid,
            access_control=skill.access_control,
            document_ids=[],
            group_code=user.group_id,
            activity_id=scope,
        )
        try:
            await get_session_service().create_session(app_name=APP_NAME, user_id=user.uid, session_id=session_id)
        except Exception as exc:  # duplicate create is benign, as in /bootstrap
            logger.info("group_session: ADK create_session non-fatal session=%s exc=%s", session_id, exc)

    logger.info(
        "group_session: group=%s scope=%s session=%s created=%s",
        user.group_id,
        scope,
        session_id,
        created,
    )
    return GroupSessionResponse(sessionId=session_id, created=created)


class RaiseHandRequest(BaseModel):
    activity_id: str = Field(default="", alias="activityId")
    activity_title: str = Field(default="", alias="activityTitle")
    model_config = {"populate_by_name": True}


class GroupSignalResponse(BaseModel):
    raised: bool
    raised_hand_at: str | None = Field(default=None, alias="raisedHandAt")
    cleared_at: str | None = Field(default=None, alias="clearedAt")
    cleared_by: str = Field(default="", alias="clearedBy")
    activity_title: str = Field(default="", alias="activityTitle")
    model_config = {"populate_by_name": True}


def _signal_response(sig) -> GroupSignalResponse:
    if sig is None:
        return GroupSignalResponse(raised=False)
    return GroupSignalResponse(
        raised=sig.is_raised,
        raisedHandAt=sig.raised_hand_at,
        clearedAt=sig.cleared_at,
        clearedBy=sig.cleared_by,
        activityTitle=sig.activity_title,
    )


@router.post("/raise-hand", response_model=GroupSignalResponse)
async def raise_hand_endpoint(
    body: RaiseHandRequest | None = None,
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupSignalResponse:
    """Raise THIS group's hand (student session, 1.1.29).

    Keyed by ``user.group_id`` — a student can only raise their own group's hand.
    Idempotent (a second raise while up is a no-op). The class is derived from
    ``anon_groups/{group_id}.classId`` so the teacher's class view can find it;
    the activity is display-only context from the body.
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.firestore import get_document
    from db.group_signals import raise_hand

    anon_doc = get_document("anon_groups", user.group_id) or {}
    class_id = anon_doc.get("classId", "") or ""
    body = body or RaiseHandRequest()
    sig = raise_hand(
        user.group_id,
        class_id=class_id,
        activity_id=body.activity_id,
        activity_title=body.activity_title,
    )
    return _signal_response(sig)


@router.post("/lower-hand", response_model=GroupSignalResponse)
async def lower_hand_endpoint(
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupSignalResponse:
    """Lower THIS group's own hand (student self-clear, 1.1.29). Idempotent."""
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.group_signals import clear_hand

    return _signal_response(clear_hand(user.group_id, cleared_by="student"))


@router.get("/signal", response_model=GroupSignalResponse)
async def get_signal_endpoint(
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupSignalResponse:
    """THIS group's current signal (1.1.29) — lets the student reconcile to the
    acknowledged state after a teacher clears the hand."""
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.group_signals import get_signal

    return _signal_response(get_signal(user.group_id))


class GroupPulseResponse(BaseModel):
    """Live pulse for a group's shared session (1.1.53 M1).

    ``revision`` bumps when a turn commits (a monotone change signal — other
    devices refetch ``/messages`` when it grows). ``turnInFlight`` is the
    (TTL-aware) turn-lock: true while some member's turn is streaming, so the
    other members' composers show "tutor is answering your group…".
    """

    revision: int
    turnInFlight: bool
    turnStartedAt: str | None = None
    # 1.1.53 M3 — how many devices are on this (group, activity) right now. A
    # count, never identities (single group voice). Drives the "N here" indicator.
    activeDevices: int = 0
    # group-recording-coordination M2/M3 — whether no device, this device, or
    # another device in the group currently holds the lesson recording lock.
    recording: Literal["none", "this_device", "another_device"] = "none"


@router.get("/pulse", response_model=GroupPulseResponse)
async def group_pulse_endpoint(
    activityId: str | None = Query(default=None),
    device: str | None = Query(default=None),
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupPulseResponse:
    """Live pulse for THIS group's shared session (1.1.53 M1 + M3).

    Keyed by ``user.group_id`` — a student reads only their own group's pulse; no
    cross-group leak. ``activityId`` scopes to the (group, activity) session (ALS-1
    (a group runs many activities, each its own conversation). ``device`` is the
    caller's ephemeral per-tab token: it heartbeats presence and returns the live
    ``activeDevices`` count (M3). Near-zero cost; polled ~2.5s while the tab is
    active. Declared BEFORE the ``GET /{group_id}`` route so it isn't captured as
    ``group_id="pulse"``.
    """
    if not user.group_id:
        raise HTTPException(status_code=404, detail="not a group-auth user")
    from db.group_sessions import read_group_pulse, touch_presence

    p = read_group_pulse(user.group_id, activity_id=activityId)
    active_devices = touch_presence(user.group_id, device, activity_id=activityId) if device else 0
    # 1.1.161 — "this group's page is open" for the teacher's live label.
    # Throttled to one write per group per 20 s; never raises.
    from db.group_work import refresh_recording_heartbeat, touch_seen

    touch_seen(user.group_id)
    recording_status = refresh_recording_heartbeat(user.group_id, device)
    return GroupPulseResponse(
        revision=int(p["revision"]),
        turnInFlight=bool(p["in_flight"]),
        turnStartedAt=p["started_at"],  # type: ignore[arg-type]
        activeDevices=active_devices,
        recording=recording_status,
    )


@router.delete("/{group_id}", status_code=204)
async def delete_group_endpoint(
    group_id: str,
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> None:
    """Revoke a group. Only the creator may delete."""
    try:
        delete_group(group_id, requesting_uid=user.uid)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except GroupNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return None


@router.get("/{group_id}", response_model=GroupMetadataResponse)
async def get_group_endpoint(
    group_id: str,
    user: User = Depends(_resolve_firebase_user_dep()),  # noqa: B008
) -> GroupMetadataResponse:
    """Return group metadata. NO member list returned (privacy)."""
    rec: GroupRecord | None = get_group(group_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="group not found")
    return GroupMetadataResponse(
        group_id=rec.group_id,
        title=rec.title,
        expires_at=rec.expires_at,
        max_concurrent_sessions=rec.max_concurrent_sessions,
    )


__all__ = ["router"]
