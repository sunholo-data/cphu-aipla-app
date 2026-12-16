"""Explicit, opt-in feedback for the dev and test UI. No automatic page events."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import UUID4, BaseModel, ConfigDict, Field

from auth import User, get_current_user
from auth.group_id_wordlist import ADJECTIVES, NOUNS
from auth.group_rate_limit import RateLimitExceeded, TokenBucketRateLimiter
from auth.guards import assert_researcher, assert_teacher
from config.environment import environment_name
from db import ui_feedback
from observability.client_error import redact


def _preview_only() -> None:
    if environment_name() not in {"dev", "test", "local"}:
        raise HTTPException(status_code=404, detail="Not found")


router = APIRouter(prefix="/api", tags=["ui-feedback"], dependencies=[Depends(_preview_only)])
_limiter = TokenBucketRateLimiter(capacity=12, refill_seconds=300.0)
_STUDENT_SCREENS = {"lessons", "chat"}
# Common paste mistakes, including preview links, spoken join codes and the legacy code shape.
_PRIVATE = re.compile(
    r"(?i:https?://|www\.|\b(?:preview-)?[a-z]+[-_.][a-z]+[-_.]?\d{2}\b)"
    r"|\b[A-Z2-9]{4}-[A-Z2-9]{4}\b"
)
_SPOKEN_CODE = re.compile(r"\b([a-z]+) (\w+) ?\d{2}\b", re.IGNORECASE)


def _contains_private_details(comment: str) -> bool:
    if redact(comment) != comment or _PRIVATE.search(comment):
        return True
    # Check the word lists for space-separated codes. Ordinary comments such
    # as "It took 15 seconds" are useful when diagnosing slow screens.
    return any(adj in ADJECTIVES and noun in NOUNS for adj, noun in _SPOKEN_CODE.findall(comment.lower()))


class Report(BaseModel):
    # The client translates these fixed labels. Never accept a raw path, title, URL or screenshot.
    screen: Literal[
        "classes",
        "class",
        "activities",
        "newActivity",
        "editActivity",
        "insights",
        "materials",
        "sims",
        "settings",
        "programme",
        "research",
        "tutors",
        "reports",
        "teacher",
        "lessons",
        "chat",
    ]
    rating: Literal["good", "bad"]
    topic: Literal["navigation", "clarity", "layout", "speed", "tools"] | None = None
    comment: str = Field(default="", max_length=500)
    language: Literal["en", "da", "bilingual"]
    viewport: Literal["narrow", "wide"]


class Submission(Report):
    model_config = ConfigDict(extra="forbid")
    requestId: UUID4


class Review(Report):
    # An explicit projection prevents document IDs and internal fields leaking to the browser.
    submittedAt: str


@router.post("/ui-feedback", status_code=204)
def submit(body: Submission, user: Annotated[User, Depends(get_current_user)]) -> None:
    student = user.auth_mode == "anonymous_group_id"
    if student:
        if not user.group_id or body.screen not in _STUDENT_SCREENS or body.comment:
            raise HTTPException(status_code=403, detail="Group feedback accepts preset choices only")
    else:
        assert_teacher(user)
        if body.screen in _STUDENT_SCREENS:
            raise HTTPException(status_code=403, detail="Group session required")
    try:
        # In-memory abuse control only. The identity never goes to the reports collection.
        _limiter.check(user.uid)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429, detail="Try later", headers={"Retry-After": str(exc.retry_after_seconds)}
        ) from exc

    comment = body.comment.strip()
    if _contains_private_details(comment):
        raise HTTPException(status_code=400, detail="Remove private details and links")
    fields = body.model_dump(exclude={"requestId"})
    fields["comment"] = comment
    if not ui_feedback.save_report(str(body.requestId), fields):
        raise HTTPException(status_code=409, detail="Feedback already submitted")


@router.get("/research/ui-feedback")
def review(response: Response, user: Annotated[User, Depends(get_current_user)]) -> list[Review]:
    assert_teacher(user)
    assert_researcher(user)
    response.headers["Cache-Control"] = "private, no-store"
    return [Review.model_validate(row) for row in ui_feedback.recent_reports()]
