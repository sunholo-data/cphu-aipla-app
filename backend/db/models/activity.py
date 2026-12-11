"""Activity — the owned, class-independent activity definition (ALS-1 M0).

Promotes the per-``(teacher, class, activity)`` ``ActivityConfig`` row to a
first-class, class-independent resource (``activity-library-sharing.md`` M0). An
activity is **owned** by a teacher, minted with an ``act-…`` id, and **assigned**
to zero or more of the owner's classes (``Class.activity_ids``).

The running skill is **resolved from content** (artefact → that sim's skill; else
the base ``concept-dialogue`` skill), NOT stored — so one activity id maps to one
instance-configured skill, which is exactly what lets a class hold *many* concept
activities (distinct activity ids, same underlying skill). That resolution lives
in ``adk/teacher_focus.py`` (M0.3); this module is just the owned content + the
ownership / sharing envelope.

Content fields mirror ``ActivityConfig`` verbatim (minus ``class_id`` /
``teacher_uid``) so the builder payload and the ``{teacher_focus}`` composition are
unchanged — only the identity, ownership, and sharing envelope is new.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from db.models.activity_config import (
    ELEMENT_REGISTRY,
    CalculatorElement,
    ChartElement,
    ChecklistItem,
    ConceptMapElement,
    Difficulty,
    DocumentElement,
    InteractionStyle,
    Language,
    MaterialRef,
    ModelTier,
    NoteElement,
    SolutionElement,
    StudentView,
    TableElement,
    WorkbenchType,
    WritingElement,
)
from db.models.activity_opening import OpeningText, StarterPrompts
from db.models.last_edit import LastEdit
from db.models.taxonomy import MAX_SUBJECT_LEN, StxLevel, normalize_subject, normalize_tags

# draft  — owner-only, not student-facing (the builder's "Save draft"; M3 surfaces it).
# private — finished, assignable to the owner's classes, students run it. NOT shared.
# published — finished AND listed in the cross-teacher catalogue (M3 — no setter yet).
Visibility = Literal["draft", "private", "published"]

_ID_PREFIX = "act-"


def mint_activity_id() -> str:
    """Mint a fresh library activity id (``act-…``).

    Distinct from any skill id by construction (the ``act-`` prefix), so an
    activity id can never collide with the shared ``concept-dialogue`` skill id —
    the root cause of the overwrite bug this entity removes.
    """
    return f"{_ID_PREFIX}{secrets.token_hex(8)}"


class ActivityLink(BaseModel):
    """ "This activity builds on that one" — CONCEPT-2 M4.

    Stored on the **from** activity, so ``from`` is implicit and cannot drift
    from the document it lives in. ``via_concepts`` names the concepts the two
    share, as the teacher's **labels** rather than node ids: ids are minted per
    activity (``_concept_slug`` on the label, or ``node-<n>`` in the builder), so
    two independently authored maps never share one even for the same concept.
    That is the correction 1.1.121's "shares node ids" assumption needed, and
    the rollup joins the same way.

    Cheap to propose (``suggest_activity_links``) and cheap to be wrong about: a
    link is navigation and provenance, not a gate on anything.
    """

    to_activity_id: str = Field(alias="toActivityId", max_length=128)
    via_concepts: list[str] = Field(default_factory=list, alias="viaConcepts", max_length=20)
    kind: Literal["prerequisite", "related"] = "prerequisite"

    model_config = ConfigDict(populate_by_name=True)


class Activity(BaseModel):
    """Firestore document at ``activities/{activity_id}``.

    camelCased in Firestore (consistent with the rest of the v6 store); the model
    accepts either casing via ``populate_by_name=True``.
    """

    activity_id: str = Field(alias="activityId", max_length=128)
    owner_uid: str = Field(alias="ownerUid")
    # The skill this activity RUNS (the "running skill"). For a concept activity
    # it's the concept-dialogue skill id; for a sim it's the sim's skill id. The
    # design doc derives this from content; we record it instead — both the create
    # flow and the backfill already know it (a legacy config's activity_id IS the
    # skill id, by the old welding), and storing it avoids a fragile backend
    # name→id + artefact→skill derivation. Many activities may share one skill_id
    # (distinct activity_ids), which is exactly what lets a class hold many concept
    # activities. Empty only for a not-yet-resolved draft.
    skill_id: str = Field(default="", alias="skillId", max_length=128)
    title: str = Field(default="", max_length=200)
    teaching_goal: str = Field(default="", alias="teachingGoal", max_length=2000)
    # 1.1.141 M3 — see ActivityConfig.tutor_notes. Visible and editable in the
    # builder; reaches the tutor only when the activity has no teaching approach.
    tutor_notes: str = Field(default="", alias="tutorNotes", max_length=2000)
    # 1.1.168 M1 — whether today's activity is an open exploration or a problem
    # to solve. None = unset (every existing activity composes byte-identically).
    task_kind: Literal["explore", "solve"] | None = Field(default=None, alias="taskKind")
    student_opening: OpeningText = Field(default="", alias="studentOpening")
    starter_prompts: StarterPrompts = Field(default_factory=list, alias="starterPrompts")
    opening_by_teacher: bool = Field(default=False, alias="openingByTeacher")
    language: Language = "da"
    difficulty: Difficulty = "standard"
    interaction_style: InteractionStyle | None = Field(default=None, alias="interactionStyle")
    persona: str | None = Field(default=None, max_length=64)
    # 1.1.142 M3 — ``smart`` starts every turn on the smart tier. Researcher-set
    # only, via its own route; the full-payload PATCH preserves it, and a
    # duplicate/adopt copy resets it (the opt-in was a researcher's decision
    # about THIS activity, not a property of its content).
    model_tier: ModelTier = Field(default="default", alias="modelTier")
    # How the student's screen is arranged (see ``StudentView``). Teacher-set in
    # the builder and carried by the full-payload save.
    student_view: StudentView = Field(default="chat", alias="studentView")
    workbench_type: WorkbenchType = Field(default="none", alias="workbenchType")
    # The vetted sim artefact this activity hosts (1.1.41). Resolved to its skill at
    # student-instantiation time (M0.3); sets workbench_type=app via the validator.
    artefact_id: str | None = Field(default=None, alias="artefactId", max_length=64)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    table: list[TableElement] = Field(default_factory=list)
    chart: list[ChartElement] = Field(default_factory=list)
    calculator: list[CalculatorElement] = Field(default_factory=list)
    note: list[NoteElement] = Field(default_factory=list)
    writing: list[WritingElement] = Field(default_factory=list)
    solution: list[SolutionElement] = Field(default_factory=list)
    document: list[DocumentElement] = Field(default_factory=list)
    concept_map: list[ConceptMapElement] = Field(default_factory=list, alias="conceptMap")
    materials: list[MaterialRef] = Field(default_factory=list)
    # CONCEPT-2 M4 — "a way to help link classes and activities together (start
    # with activities)". A class-level graph is downstream of activities being
    # linked, not a second authoring surface.
    links: list[ActivityLink] = Field(default_factory=list, max_length=50)
    # 1.1.61 — the teacher's OWN organising facets, sharing the document
    # vocabulary (db/models/taxonomy.py) so the two libraries compose.
    #
    # These hold ONLY what a teacher explicitly set. The facets an activity gets
    # from the documents it cites are NOT copied here — they are derived at read
    # time (see `db.activities.inherited_facets_for`) and travel as separate
    # `inherited*` fields on the API response. That split is the whole design:
    # a stored copy would need a backfill, would go stale the moment a document
    # is re-tagged, and would make an override indistinguishable from an
    # inheritance. It is also exactly the shape of the 1.1.58 M2 bug, where
    # `subject` sat on the model for two and a half weeks with no write path.
    tags: list[str] = Field(default_factory=list)
    subject: str | None = Field(default=None, max_length=MAX_SUBJECT_LEN)
    level: StxLevel | None = None
    # Sharing envelope. Default ``private`` (not ``draft``): today's builder has no
    # separate publish step, so a created+assigned activity is immediately
    # student-facing — preserving the current "create → live" behaviour. ``draft``
    # is an explicit future opt-in; ``published`` has no setter until M3.
    visibility: Visibility = "private"
    # Provenance for duplicate / adopt (1.1.19 M3 / M2 here). Nullable until set.
    source_activity_id: str | None = Field(default=None, alias="sourceActivityId", max_length=128)
    source_owner_uid: str | None = Field(default=None, alias="sourceOwnerUid")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    updated_at: datetime | None = Field(default=None, alias="updatedAt")
    deleted_at: datetime | None = Field(default=None, alias="deletedAt")
    last_edited_by: LastEdit | None = Field(default=None, alias="lastEditedBy")
    """1.1.123 M3 — the NON-owner (a researcher) who last wrote this activity, and
    when. Never set by the owner's own edits."""

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def _backfill_workbench_type(self) -> Activity:
        """An activity hosting a sim implies an ``app`` workbench (mirrors
        ``ActivityConfig``). An explicitly chosen type is never overridden."""
        if self.workbench_type == "none" and self.artefact_id:
            self.workbench_type = "app"
        return self

    @model_validator(mode="after")
    def _canonicalise_facets(self) -> Activity:
        """Normalise tags/subject on the MODEL, not at each call site (1.1.61).

        Every write path (POST, PATCH, the co-pilot, the CLI, a backfill) builds
        an ``Activity``, so doing it here means none of them can forget and store
        an uncanonical tag that then fails to match a chip click. The document
        side normalises per-route; this is the tighter version of that.
        """
        self.tags = normalize_tags(self.tags)
        self.subject = normalize_subject(self.subject)
        return self

    @model_validator(mode="after")
    def _enforce_element_caps(self) -> Activity:
        """Reject configs whose element lists exceed the registry cap (1.1.38) —
        ``ELEMENT_REGISTRY`` is the single source of element bounds."""
        for spec in ELEMENT_REGISTRY.values():
            value = getattr(self, spec.field, None)
            if isinstance(value, list) and len(value) > spec.max_items:
                raise ValueError(f"{spec.field} has {len(value)} items, exceeds the maximum of {spec.max_items}")
        return self

    @property
    def owner_id(self) -> str:
        """Satisfies the ``_HasAccess`` protocol used by the ownership helpers."""
        return self.owner_uid


__all__ = ["Activity", "Visibility", "mint_activity_id"]
