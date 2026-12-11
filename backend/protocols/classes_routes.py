"""REST endpoints for the Class collection (1.A teacher-permission-model).

Eight endpoints under ``/api/classes/*`` — CRUD + lessons + group codes
+ soft-delete. Every endpoint gates on ``user.is_teacher`` (set by M3
in the Firebase + LOCAL_MODE auth paths). Ownership is enforced
per-resource: a teacher can only read/write classes whose ``owner_uid``
matches their own. A ``role:researcher`` may read AND write any class
(1.1.5 / 1.1.123) but never delete one — see ``_load_readable`` /
``_load_editable`` / ``_load_owned``.

The PATCH ``/lessons`` endpoint is the cross-collection operation: it
both updates ``Class.lessons`` AND writes the class's ``tag_namespace``
into each affected Skill's ``accessControl.tags`` so the existing 5-type
AccessControl evaluator picks up the binding without any code changes
(axiom 9: ``AccessContext.can_access`` stays untouched).

OTel spans are tagged with ``class_id`` + ``teacher_uid`` so observability
queries can filter teacher operations by class.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field

from analytics import cost_queries
from analytics.auth import assert_can_read_class
from auth import User, get_current_user
from auth import assert_teacher as _assert_teacher
from auth.owner_labels import resolve_owner_labels
from db.activities import copy_activity, create_activity, get_activity
from db.checklist_progress import clear_progress_for_group as clear_checklist_progress
from db.classes import (
    GroupCodeNotInClass,
    add_activities,
    add_lessons,
    create_class,
    get_class,
    list_all_classes,
    list_classes_for_owner,
    mint_group_codes_under_class,
    remove_activities,
    remove_lessons,
    revoke_class,
    revoke_group_code,
    stamp_last_edit,
    update_class,
)
from db.concept_progress import clear_progress_for_group as clear_concept_progress
from db.firestore import get_document, set_document
from db.group_sessions import archive_session_for_group
from db.models.class_ import Class
from db.models.last_edit import LastEdit
from db.table_progress import clear_progress_for_group as clear_table_progress
from skills import skill_config

log = logging.getLogger(__name__)
_tracer = trace.get_tracer(__name__)

router = APIRouter(prefix="/api/classes", tags=["classes"])


# ---------------------------------------------------------------------------
# Request / response shapes
# ---------------------------------------------------------------------------


class ClassCreate(BaseModel):
    """Body for ``POST /api/classes``."""

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class ClassForTeacher(BaseModel):
    """Body for ``POST /api/classes/for-teacher`` (1.1.124 M2)."""

    owner_uid: str = Field(alias="ownerUid", min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    #: One of the RESEARCHER's own classes to copy activities from. Optional —
    #: without it the teacher gets an empty class plus a code.
    template_class_id: str | None = Field(default=None, alias="templateClassId", max_length=128)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class ClassUpdate(BaseModel):
    """Body for ``PATCH /api/classes/{class_id}``."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    cohort: str | None = Field(default=None, max_length=64)
    """1.1.9 — set/clear the cohort tag for the researcher cost view.
    Empty string clears it; None leaves it unchanged."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class LessonsPatch(BaseModel):
    """Body for ``PATCH /api/classes/{class_id}/lessons``."""

    add: list[str] = Field(default_factory=list)
    remove: list[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class ActivitiesPatch(BaseModel):
    """Body for ``PATCH /api/classes/{class_id}/activities`` (ALS-1 M1)."""

    add: list[str] = Field(default_factory=list)
    remove: list[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class GroupsMint(BaseModel):
    """Body for ``POST /api/classes/{class_id}/groups``."""

    count: int = Field(default=1, ge=1, le=50)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


# ---------------------------------------------------------------------------
# Guards + helpers
# ---------------------------------------------------------------------------


def _load_owned(class_id: str, user: User) -> Class:
    """Load + ownership-check. 404 if not found OR not owned (don't
    leak existence to non-owners). 410 if soft-deleted."""
    cls = get_class(class_id)
    if cls is None or cls.owner_uid != user.uid:
        raise HTTPException(status_code=404, detail="class not found")
    return cls


def _load_readable(class_id: str, user: User) -> Class:
    """Load a class the caller may READ — owner OR researcher (sprint
    1.1.5). Same enumeration-resistant 404 for non-owner non-researcher
    as ``_load_owned``. Researcher reads tag the OTel span via
    ``assert_can_read_class``. Use on READ routes only; write/mint/delete
    keep ``_load_owned``."""
    try:
        assert_can_read_class(user, class_id)
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail="class not found") from exc
    cls = get_class(class_id)
    if cls is None:  # pragma: no cover — assert_can_read_class already guards
        raise HTTPException(status_code=404, detail="class not found")
    return cls


def _load_editable(class_id: str, user: User) -> Class:
    """Load a class the caller may WRITE — owner OR researcher (1.1.123 M2).

    The write twin of ``_load_readable``: the assistance bypass, so a researcher
    can fix a stuck teacher's class rather than publish-and-ask-them-to-adopt.
    Same enumeration-resistant 404 for a non-owner non-researcher. A researcher
    reaching another teacher's class tags the span exactly as the read does.

    **Not used by ``DELETE /{class_id}``** — deleting a teacher's class is not
    assistance; that route keeps ``_load_owned``.
    """
    cls = get_class(class_id)
    if cls is None:
        raise HTTPException(status_code=404, detail="class not found")
    if cls.owner_uid != user.uid:
        if not user.is_researcher:
            raise HTTPException(status_code=404, detail="class not found")
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("auth.researcher_bypass", True)
            span.set_attribute("class_id", class_id)
    return cls


def _stamp_if_on_behalf(cls: Class, user: User) -> None:
    """After a successful write: if the caller is not the owner, record who it
    was (1.1.123 M3). An owner's own edit leaves ``lastEditedBy`` untouched."""
    if cls.owner_uid != user.uid:
        stamp_last_edit(cls.class_id, user.uid)
        log.info("classes_route: class=%s edited on behalf of owner=%s by=%s", cls.class_id, cls.owner_uid, user.uid)


def _serialize(cls: Class) -> dict:
    return cls.model_dump(by_alias=True, mode="json")


def _serialize_with_edit_label(cls: Class) -> dict:
    """``_serialize`` plus a friendly ``lastEditedByLabel`` when someone other
    than the owner last wrote the class — so the page can say *"Last edited by
    JB"* rather than show a uid. Best-effort, like ``ownerLabel``."""
    row = _serialize(cls)
    if cls.last_edited_by:
        label = resolve_owner_labels({cls.last_edited_by.uid}).get(cls.last_edited_by.uid)
        if label:
            row["lastEditedByLabel"] = label
    return row


def _tag_span(class_id: str, teacher_uid: str) -> None:
    """Tag the current OTel span with class identity (axiom 8 — every
    class-routes span carries class_id + teacher_uid for observability
    queries / per-class budget enforcement attribution).

    Records the attributes on the current span without creating a new
    one. Safe to call even when no tracer is configured — returns
    silently if the current span is non-recording.
    """
    span = trace.get_current_span()
    if not span.is_recording():
        return
    span.set_attribute("class_id", class_id)
    span.set_attribute("teacher_uid", teacher_uid)


# ---------------------------------------------------------------------------
# Skill access-control mutation
# ---------------------------------------------------------------------------


def _add_namespace_to_skill_tags(skill_id: str, tag_namespace: str) -> None:
    """Append the class's tag namespace to a Skill's ``accessControl.tags``.

    Idempotent — calling twice produces no duplicates. Only mutates
    skills that are already ``type="tagged"`` or ``type="private"``.
    Public skills are intentionally left alone: they are discoverable by
    all teachers and students via the public evaluator regardless of
    class assignment. Mutating them to ``tagged`` would hide them from
    every teacher who doesn't carry the class tag — the bug that caused
    Boldkast to vanish from the catalogue after the first assignment.

    For class-lesson assignment, ``Class.lessons`` is the authoritative
    record; students receive ``skill_ids`` live-resolved from that list
    at join time. Tag mutation is only needed for teacher-private skills
    that are restricted to specific classes.
    """
    cfg = skill_config.get_skill(skill_id)
    if cfg is None:
        raise HTTPException(status_code=404, detail=f"skill {skill_id} not found")

    if cfg.access_control.type == "public":
        # Public skills stay public. Class assignment is tracked in
        # Class.lessons only; no access-control mutation needed.
        return

    doc = get_document("skills", skill_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"skill {skill_id} not found")

    ac = doc.get("accessControl") or {"type": "tagged", "tags": []}
    existing_tags = list(ac.get("tags") or [])
    if tag_namespace not in existing_tags:
        existing_tags.append(tag_namespace)
    doc["accessControl"] = {"type": "tagged", "tags": existing_tags}
    set_document("skills", skill_id, doc)


def _remove_namespace_from_skill_tags(skill_id: str, tag_namespace: str) -> None:
    """Drop the class's tag namespace from a Skill's ``accessControl.tags``.

    No-op for public skills (they were never tagged in the first place).
    For tagged skills, removes the namespace; if the resulting tags list
    is empty, the skill stays ``type="tagged"`` with an empty list
    (effectively private until re-tagged or reset via the admin endpoint).
    """
    cfg = skill_config.get_skill(skill_id)
    if cfg is None:
        return  # skill already gone — nothing to do

    if cfg.access_control.type == "public":
        return  # public skills were never tagged; nothing to undo

    doc = get_document("skills", skill_id)
    if doc is None:
        return

    ac = doc.get("accessControl") or {}
    existing_tags = list(ac.get("tags") or [])
    if tag_namespace in existing_tags:
        existing_tags.remove(tag_namespace)
        doc["accessControl"] = {"type": "tagged", "tags": existing_tags}
        set_document("skills", skill_id, doc)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("", status_code=201)
async def post_class(
    body: ClassCreate,
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Create a class owned by the current teacher."""
    _assert_teacher(user)
    cls = Class.create_for_teacher(
        owner_uid=user.uid,
        name=body.name,
        description=body.description,
    )
    create_class(cls)
    _tag_span(cls.class_id, user.uid)
    log.info("classes_route: created class=%s teacher=%s", cls.class_id, user.uid)
    return _serialize(cls)


@router.post("/for-teacher", status_code=201)
async def post_class_for_teacher(
    body: ClassForTeacher,
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Set up a class FOR another teacher, ready to share (1.1.124 M2).

    Researcher-only. The class is **owned by the teacher**; the template's
    activities are copied into the teacher's library (owned by them, provenance
    to the researcher's originals) and assigned; one join code is minted **if
    the teacher may spend** — evaluated on the teacher's register tier, never the
    researcher's, so a visitor-tier teacher gets the class and no code, exactly
    as the demo seed does. Every row is stamped ``lastEditedBy`` the researcher.

    Copies are saved ``private``, not ``draft``: the draft state exists so a
    teacher reviews a copy before it can reach students, and here the researcher
    choosing the template IS that review. Keeping them draft would hand the
    teacher a class whose activities 409 on assignment.
    """
    from auth.access_tiers import can_spend
    from db.teacher_access import grant_for_uid

    _assert_teacher(user)
    if not user.is_researcher:
        raise HTTPException(status_code=403, detail="researcher access required")

    template: Class | None = None
    if body.template_class_id:
        template = get_class(body.template_class_id)
        if template is None or template.owner_uid != user.uid:
            raise HTTPException(status_code=404, detail="template class not found")

    cls = Class.create_for_teacher(owner_uid=body.owner_uid, name=body.name, description=body.description)
    create_class(cls)

    copied: list[str] = []
    if template is not None:
        for activity_id in template.activity_ids:
            source = get_activity(activity_id)
            if source is None:
                continue
            copy = copy_activity(source, new_owner_uid=body.owner_uid).model_copy(
                update={"visibility": "private", "last_edited_by": LastEdit.now(user.uid)}
            )
            copied.append(create_activity(copy).activity_id)
        if copied:
            add_activities(cls.class_id, copied)

    grant = grant_for_uid(body.owner_uid)
    codes = mint_group_codes_under_class(cls.class_id, count=1) if grant and can_spend(grant.tier) else []

    stamp_last_edit(cls.class_id, user.uid)
    span = trace.get_current_span()
    if span.is_recording():
        span.set_attribute("auth.researcher_bypass", True)
        span.set_attribute("class_id", cls.class_id)
    log.info(
        "classes_route: class=%s set up for owner=%s by=%s template=%s activities=%d code=%s",
        cls.class_id,
        body.owner_uid,
        user.uid,
        body.template_class_id or "-",
        len(copied),
        codes[0] if codes else "-(no spend authority)",
    )
    reloaded = get_class(cls.class_id)
    return {**_serialize(reloaded or cls), "codes": codes, "copiedActivityIds": copied}


@router.get("")
async def list_classes(
    scope: str = Query(default="own"),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """List classes.

    - ``scope=own`` (default): classes owned by the caller — unchanged.
    - ``scope=all``: every class across all teachers — researcher-only
      (sprint 1.1.5 Research view). Non-researchers get 403 even via a
      URL-hack, never a silent fallback to own-scope.
    """
    _assert_teacher(user)
    if scope == "all":
        if not user.is_researcher:
            raise HTTPException(status_code=403, detail="researcher access required")
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("auth.researcher_bypass", True)
        # 1.1.146 M4 — a class its teacher deleted is still evidence. It stays
        # listed for researchers, carrying ``revoked: true`` so the page can
        # mark it "deleted by teacher". Owner lists are unchanged.
        classes = list_all_classes(include_revoked=True)
        # Friendly owner labels (display name / email) so the research view
        # doesn't show raw Firebase uids. Best-effort — unresolved owners carry
        # no label and the client falls back to the uid.
        labels = resolve_owner_labels({c.owner_uid for c in classes})
        rows: list[dict] = []
        for c in classes:
            row = _serialize(c)
            label = labels.get(c.owner_uid)
            if label:
                row["ownerLabel"] = label
            rows.append(row)
        return {"classes": rows, "scope": "all"}
    classes = list_classes_for_owner(user.uid)
    return {"classes": [_serialize(c) for c in classes], "scope": "own"}


@router.get("/activity")
async def list_classes_activity(
    scope: str = Query(default="own"),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Per-class activity at a glance — sessions, turns, groups that spoke,
    last message — for the class list (2026-09-11).

    Same scope rule as ``GET /api/classes``: ``own`` for anyone, ``all`` for
    researchers only, 403 otherwise. Separate from the list so a slow read
    here never delays the class table; the client fills the column in after.

    Declared BEFORE ``/{class_id}`` — a path literal after a path parameter
    is unreachable, and ``activity`` would otherwise 404 as a class id.
    """
    _assert_teacher(user)
    if scope == "all":
        if not user.is_researcher:
            raise HTTPException(status_code=403, detail="researcher access required")
        classes = list_all_classes(include_revoked=True)
    else:
        classes = list_classes_for_owner(user.uid)

    from db.chat_sessions import summarize_activity_for_group_codes

    return {
        "scope": "all" if scope == "all" else "own",
        "activity": {c.class_id: summarize_activity_for_group_codes(list(c.group_codes)) for c in classes},
    }


@router.get("/{class_id}")
async def get_one(
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Get one class — owner, or any class for a researcher (sprint 1.1.5)."""
    _assert_teacher(user)
    cls = _load_readable(class_id, user)
    _tag_span(class_id, user.uid)
    return _serialize_with_edit_label(cls)


@router.patch("/{class_id}")
async def patch_class(
    body: ClassUpdate,
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Update name, description and/or cohort of a class. Owner or researcher."""
    _assert_teacher(user)
    cls = _load_editable(class_id, user)
    update_class(class_id, name=body.name, description=body.description, cohort=body.cohort)
    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    reloaded = get_class(class_id)
    if reloaded is None:  # paranoia — update_class shouldn't drop the doc
        raise HTTPException(status_code=500, detail="class disappeared during update")
    return _serialize(reloaded)


@router.delete("/{class_id}")
async def delete_class(
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Soft-delete (idempotent). **Owner-only** — the one class write the
    researcher bypass does not cover (1.1.123): deleting a teacher's class is
    not assistance."""
    _assert_teacher(user)
    _load_owned(class_id, user)
    revoke_class(class_id)
    _tag_span(class_id, user.uid)
    log.info("classes_route: revoked class=%s teacher=%s", class_id, user.uid)
    return {"revoked": True, "classId": class_id}


@router.patch("/{class_id}/lessons")
async def patch_lessons(
    body: LessonsPatch,
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Add and/or remove skills from a class.

    Idempotent on both add and remove. ALSO writes the class's tag
    namespace into each affected ``Skill.accessControl.tags`` so the
    existing tagged-access evaluator picks up the binding.
    """
    _assert_teacher(user)
    cls = _load_editable(class_id, user)

    if body.add:
        for skill_id in body.add:
            _add_namespace_to_skill_tags(skill_id, cls.tag_namespace)
        add_lessons(class_id, body.add)

    if body.remove:
        for skill_id in body.remove:
            _remove_namespace_from_skill_tags(skill_id, cls.tag_namespace)
        remove_lessons(class_id, body.remove)

    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    reloaded = get_class(class_id)
    if reloaded is None:
        raise HTTPException(status_code=500, detail="class disappeared during lessons update")
    return _serialize(reloaded)


@router.patch("/{class_id}/activities")
async def patch_activities(
    body: ActivitiesPatch,
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Assign / unassign activities to a class (ALS-1 M1). Every added activity
    must belong to the CLASS OWNER — you can only assign activities the class's
    teacher owns (the cross-teacher path is adopt-by-copy on the library page,
    never a direct assign). The caller is the owner, or a researcher acting for
    them (1.1.123 M2) — in which case the rule is the same, keyed on the owner
    rather than the caller, so a researcher's own activity is not assignable
    into a teacher's class either.
    Idempotent. No skill-tag mutation: the student lesson list resolves from
    ``Class.activity_ids`` (each activity carries its own running skill).

    A **draft** activity is not assignable (ALS-SHARE-UX): a freshly-copied
    activity must be reviewed + saved (→ private) before it reaches students, so
    adding one returns 409. Removing is always allowed."""
    _assert_teacher(user)
    cls = _load_editable(class_id, user)

    for activity_id in body.add:
        activity = get_activity(activity_id)
        if activity is None or activity.owner_uid != cls.owner_uid:
            raise HTTPException(status_code=404, detail=f"activity not found: {activity_id}")
        if activity.visibility == "draft":
            raise HTTPException(
                status_code=409,
                detail=f"activity is a draft; review and save it before assigning: {activity_id}",
            )
    if body.add:
        add_activities(class_id, body.add)
    if body.remove:
        remove_activities(class_id, body.remove)

    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    reloaded = get_class(class_id)
    if reloaded is None:
        raise HTTPException(status_code=500, detail="class disappeared during activities update")
    return _serialize(reloaded)


@router.post("/{class_id}/groups", status_code=201)
async def post_groups(
    body: GroupsMint,
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Mint N group codes under this class. Returns the freshly-minted codes.
    Owner or researcher (1.1.123 M2)."""
    _assert_teacher(user)
    cls = _load_editable(class_id, user)
    codes = mint_group_codes_under_class(class_id, count=body.count)
    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    log.info(
        "classes_route: minted %d codes class=%s teacher=%s",
        len(codes),
        class_id,
        user.uid,
    )
    return {"codes": codes, "classId": class_id}


@router.delete("/{class_id}/groups/{code}")
async def delete_group(
    class_id: str = Path(...),
    code: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Revoke a single group code. Idempotent — calling on an already-
    revoked code is a no-op.

    1.1.146 — Revoke ends ACCESS, not evidence: the code is tombstoned (it
    cannot join, its outstanding tokens are refused on any instance, and the
    string is never reissued) but stays on the class roster, so its sessions
    remain reviewable by the owner and by researchers. A code not bound to
    this class is a 404, never a write to another class's binding."""
    _assert_teacher(user)
    cls = _load_editable(class_id, user)
    try:
        revoke_group_code(class_id, code, revoked_by=user.uid)
    except GroupCodeNotInClass as exc:
        raise HTTPException(status_code=404, detail="group code not found") from exc
    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    log.info("classes_route: revoked code=%s class=%s teacher=%s", code, class_id, user.uid)
    return {"revoked": True, "code": code, "classId": class_id}


@router.post("/{class_id}/groups/{code}/reset-session", status_code=204)
async def reset_group_session(
    class_id: str = Path(...),
    code: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    """Archive the active session for a group code so the next join starts fresh.

    Idempotent — calling when no session exists is a no-op. Does NOT
    rotate or revoke the group code itself; students can still rejoin
    with the same code and will receive a blank session.
    """
    _assert_teacher(user)
    cls = _load_editable(class_id, user)
    if code not in cls.group_codes:
        raise HTTPException(status_code=404, detail="group code not found")
    if code in cls.revoked_group_codes:
        # 1.1.146 — a revoked code's sessions are evidence now; "start over"
        # would archive them and clear its progress for no live group.
        raise HTTPException(status_code=409, detail="group code is revoked")
    archive_session_for_group(code)
    # PILOT-1 M0 (2026-08-10) — "reset" means start over, so the group's PROGRESS
    # goes with the conversation. Leaving it was the root cause of Aswin's
    # 2026-08-10 report: a wiped conversation plus surviving marks put the tutor
    # in a state where it skipped a lesson it could not see the student do.
    # Both stores clear together — clearing one reproduces the bug in the other.
    cleared_checklist = clear_checklist_progress(code)
    cleared_concepts = clear_concept_progress(code)
    # 1.1.88 — the table is the fourth per-group store and clears with the other
    # two, for the same reason: a grid of readings belongs to the activity run
    # that produced it, and one left behind is a table the next lesson inherits
    # without anyone having entered it. (writing_progress deliberately does NOT
    # clear — a student's prose is their own work, not a marker of a lesson.)
    cleared_tables = clear_table_progress(code)
    _stamp_if_on_behalf(cls, user)
    _tag_span(class_id, user.uid)
    log.info(
        "classes_route: reset session for code=%s class=%s teacher=%s "
        "(cleared %d checklist + %d concept + %d table progress docs)",
        code,
        class_id,
        user.uid,
        cleared_checklist,
        cleared_concepts,
        cleared_tables,
    )


class RecentSessionRow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    session_id: str = Field(alias="sessionId")
    owner_uid: str = Field(alias="ownerUid")
    skill_id: str = Field(alias="skillId")
    group_code: str | None = Field(default=None, alias="groupCode")
    last_message_at: str = Field(alias="lastMessageAt")
    turn_count: int = Field(alias="turnCount")
    title: str | None = None


class RecentSessionsResponse(BaseModel):
    sessions: list[RecentSessionRow]


@router.get("/{class_id}/recent-sessions", response_model=RecentSessionsResponse)
async def list_class_recent_sessions(
    class_id: str = Path(...),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),  # noqa: B008
) -> RecentSessionsResponse:
    """List recent student sessions across all group codes in a class.

    Returns the newest sessions (by lastMessageAt) for any group code
    that belongs to this class. Owner — or a researcher reading any
    class (sprint 1.1.5).
    """
    _assert_teacher(user)
    cls = _load_readable(class_id, user)
    _tag_span(class_id, user.uid)

    from db.chat_sessions import list_sessions_for_group_codes

    sessions = list_sessions_for_group_codes(list(cls.group_codes), page_size=page_size)
    rows = [
        RecentSessionRow(
            sessionId=s.session_id,
            ownerUid=s.owner_uid,
            skillId=s.skill_id,
            groupCode=s.group_code,
            lastMessageAt=s.last_message_at.isoformat(),
            turnCount=s.turn_count,
            title=s.title,
        )
        for s in sessions
    ]
    return RecentSessionsResponse(sessions=rows)


@router.get("/{class_id}/spend")
async def get_class_spend(
    class_id: str = Path(...),
    period: str = Query(default="this_month"),
    user: User = Depends(get_current_user),  # noqa: B008
) -> dict:
    """Per-class spend breakdown (sprint 1.1.9).

    Owner — or a researcher reading any class (via ``_load_readable``).
    ``period`` is ``this_month`` (default) / ``last_month`` / ``all_time``.
    Returns EUR totals + by-activity (titled) / by-group / by-model / by-day
    + a linear month-end projection for ``this_month``.
    """
    _assert_teacher(user)
    _load_readable(class_id, user)
    _tag_span(class_id, user.uid)
    if period not in ("this_month", "last_month", "all_time"):
        raise HTTPException(status_code=400, detail=f"invalid period {period!r}")
    # 1.1.131: synchronous BigQuery — off the event loop.
    return await asyncio.to_thread(cost_queries.class_spend, class_id, period)  # type: ignore[arg-type]


class RaisedHandRow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    group_id: str = Field(alias="groupId")
    activity_id: str = Field(default="", alias="activityId")
    activity_title: str = Field(default="", alias="activityTitle")
    raised_hand_at: str = Field(alias="raisedHandAt")


class ClassSignalsResponse(BaseModel):
    calls: list[RaisedHandRow]


class LiveGroupRow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    group_id: str = Field(alias="groupId")
    status: str
    turns: int
    last_activity_at: str = Field(alias="lastActivityAt")
    idle_seconds: int = Field(alias="idleSeconds")
    stuck: bool
    activity_title: str = Field(default="", alias="activityTitle")
    skill_id: str = Field(default="", alias="skillId")
    #: 1.1.161 — where the latest activity was ("chat", "table", "sim", …) and
    #: whether a tab of the group is open (None: could not be read).
    last_work_kind: str = Field(default="chat", alias="lastWorkKind")
    page_open: bool | None = Field(default=None, alias="pageOpen")


class LiveClassResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    calls: list[RaisedHandRow]
    groups: list[LiveGroupRow]
    summary: dict | None = None  # M1 (placeholder-framework LLM roll-up) populates this
    generated_at: str = Field(alias="generatedAt")


def _raised_hand_rows(class_id: str) -> list[RaisedHandRow]:
    from db.group_signals import list_raised_for_class

    return [
        RaisedHandRow(
            groupId=s.group_id,
            activityId=s.activity_id,
            activityTitle=s.activity_title,
            raisedHandAt=s.raised_hand_at or "",
        )
        for s in list_raised_for_class(class_id)
    ]


@router.get("/{class_id}/signals", response_model=ClassSignalsResponse)
async def list_class_signals(
    class_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> ClassSignalsResponse:
    """Groups in this class with an active raised hand (1.1.29).

    Owner — or a researcher reading any class. Lightweight payload, designed to
    be polled ~10s on the live class view for near-real-time calls.
    """
    _assert_teacher(user)
    _load_readable(class_id, user)
    _tag_span(class_id, user.uid)
    return ClassSignalsResponse(calls=_raised_hand_rows(class_id))


@router.get("/{class_id}/live", response_model=LiveClassResponse)
async def get_class_live(
    class_id: str = Path(...),
    lang: str = Query("da"),
    user: User = Depends(get_current_user),  # noqa: B008
) -> LiveClassResponse:
    """The live teacher dashboard payload (1.1.31 M0, un-gated).

    Composes the incoming raised hands (1.1.29) with deterministic per-group
    signals (active/idle, turns, last-activity, "stuck"). ``summary`` is null
    until the M1 placeholder-framework roll-up is wired — the deterministic
    layer never depends on the LLM layer (graceful degradation). Owner or
    researcher.
    """
    _assert_teacher(user)
    cls = _load_readable(class_id, user)
    _tag_span(class_id, user.uid)

    from datetime import UTC, datetime

    from analytics.live_class import compute_group_signals
    from analytics.live_class_summary import resolve_live_summary

    # LIVE view: only codes that still work (1.1.146).
    # Off the event loop (1.1.131): one index query plus one work-stamp read per
    # group (1.1.161), polled every 10 s by every open class page.
    signals = await asyncio.to_thread(compute_group_signals, cls.active_group_codes)
    groups = [
        LiveGroupRow(
            groupId=g.group_code,
            status=g.status,
            turns=g.turns,
            lastActivityAt=g.last_activity_at,
            idleSeconds=g.idle_seconds,
            stuck=g.stuck,
            activityTitle=g.activity_title,
            skillId=g.skill_id,
            lastWorkKind=g.last_work_kind,
            pageOpen=g.page_open,
        )
        for g in signals
    ]
    # Placeholder-framework roll-up (env-gated; cached/debounced). Failure or
    # disabled → None, and the deterministic layer above still renders.
    # The teacher's own DA | EN choice, sent by the page (1.1.163 M4); anything
    # else falls back to Danish inside resolve_live_summary.
    summary_obj = await resolve_live_summary(class_id, signals, lang=lang)
    summary = (
        {
            "text": summary_obj.text,
            "framework": summary_obj.framework,
            "generatedAt": summary_obj.generated_at,
        }
        if summary_obj
        else None
    )
    return LiveClassResponse(
        calls=_raised_hand_rows(class_id),
        groups=groups,
        summary=summary,
        generatedAt=datetime.now(UTC).isoformat(),
    )


class GroupSheetChange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    title: str
    words_before: int = Field(alias="wordsBefore")
    words_now: int = Field(alias="wordsNow")


class GroupSimChange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    name: str
    changes: int


class GroupWindowResponse(BaseModel):
    """What one group did in the last N minutes, counted (1.1.163 M1).

    ``synopsis`` is the written paragraph of M2 and stays null until that ships;
    the counted fields never depend on it.
    """

    model_config = ConfigDict(populate_by_name=True)
    group_id: str = Field(alias="groupId")
    minutes: int
    since: str
    until: str
    questions: int
    feedback_requests: int = Field(alias="feedbackRequests")
    tutor_turns: int = Field(alias="tutorTurns")
    tools: dict[str, int]
    sheets: list[GroupSheetChange]
    sims: list[GroupSimChange]
    documents_opened: int = Field(alias="documentsOpened")
    table_edits: int = Field(alias="tableEdits")
    last_activity_at: str | None = Field(default=None, alias="lastActivityAt")
    empty: bool
    synopsis: str | None = None
    synopsis_generated_at: str | None = Field(default=None, alias="synopsisGeneratedAt")


#: The window choices the live view offers (1.1.163). Past 20 minutes the
#: teacher wants the report, which covers the whole session.
GROUP_WINDOW_MINUTES = (5, 10, 20)


@router.get("/{class_id}/groups/{group_code}/recent", response_model=GroupWindowResponse)
async def get_group_recent(
    class_id: str = Path(...),
    group_code: str = Path(...),
    minutes: int = Query(10),
    lang: str = Query("da"),
    user: User = Depends(get_current_user),  # noqa: B008
) -> GroupWindowResponse:
    """What one group did in the last ``minutes`` (5, 10 or 20), counted + synopsis (1.1.163).

    The live view's expanding row (1.1.163). Owner or researcher, like ``/live``.
    The code must be a live code of THIS class: the route takes a code, never a
    name, and a code from another class is refused as not found. Reads BigQuery
    off the event loop (1.1.131). A failed read is a 503, never an empty
    window: "nothing happened" and "could not read" are different answers.
    """
    _assert_teacher(user)
    if minutes not in GROUP_WINDOW_MINUTES:
        raise HTTPException(status_code=422, detail=f"minutes must be one of {list(GROUP_WINDOW_MINUTES)}")
    cls = _load_readable(class_id, user)
    _tag_span(class_id, user.uid)
    if group_code not in cls.active_group_codes:
        raise HTTPException(status_code=404, detail="group not found")

    from analytics.group_synopsis import resolve_group_synopsis
    from analytics.group_window import read_group_window

    try:
        win = await asyncio.to_thread(read_group_window, group_code, minutes)
    except Exception as exc:
        log.warning("group recent: window read failed for %s (%s)", group_code, type(exc).__name__)
        raise HTTPException(status_code=503, detail="could not read the group's recent activity") from exc

    syn = await resolve_group_synopsis(
        win,
        user=user,
        minutes=minutes,
        lang=lang,
        recording_enabled=bool(getattr(cls, "recording_enabled", False)),
    )
    return GroupWindowResponse(
        groupId=group_code,
        minutes=minutes,
        since=win.since.isoformat(),
        until=win.until.isoformat(),
        questions=win.questions,
        feedbackRequests=win.feedback_requests,
        tutorTurns=win.tutor_turns,
        tools=win.tools,
        sheets=[GroupSheetChange(title=c.title, wordsBefore=c.words_before, wordsNow=c.words_now) for c in win.sheets],
        sims=[GroupSimChange(id=c.server, name=c.name, changes=c.changes) for c in win.sims],
        documentsOpened=win.documents_opened,
        tableEdits=win.table_edits,
        lastActivityAt=win.last_activity_at.isoformat() if win.last_activity_at else None,
        empty=win.empty,
        synopsis=syn.text if syn else None,
        synopsisGeneratedAt=syn.generated_at if syn else None,
    )


@router.post("/{class_id}/signals/{group_id}/ack", status_code=204)
async def ack_class_signal(
    class_id: str = Path(...),
    group_id: str = Path(...),
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    """Acknowledge (clear) a group's raised hand (1.1.29).

    Owner or researcher. Idempotent. 404 if the group is not in this class
    (a teacher can only clear hands for their own class's groups).
    """
    _assert_teacher(user)
    cls = _load_readable(class_id, user)
    _tag_span(class_id, user.uid)
    if group_id not in cls.group_codes:
        raise HTTPException(status_code=404, detail="group not in this class")

    from db.group_signals import clear_hand

    clear_hand(group_id, cleared_by=user.uid)


__all__ = ["router"]
