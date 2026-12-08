"""ADK Agent factory — creates agents from SkillConfig documents.

Workshop W2b — ADK: The Foundation (factory)
  `create_agent()` reads a SkillConfig from Firestore and assembles an
  LlmAgent. The three-line model router (Gemini / Claude / LiteLlm) and
  the `_HeuristicRouter` thinking-tier are the moments to linger on during
  the talk — they show what ADK's model abstraction buys you.

The factory has three layers:
  1. `resolve_model(model_id)` — maps a skill's model string to the correct
     ADK model wrapper (Gemini / Claude / LiteLlm).
  2. `resolve_tools(...)` — from `adk.tools` — wraps callables as
     FunctionTool instances for the agent.
  3. `create_agent(skill_config, user)` and `create_agent_with_thinking(...)`
     — assemble the above into an ADK LlmAgent with per-user callbacks.

Thinking strategy (3 tiers, see docs/design/v6.0.0/agent-factory.md):
  A. Gemini only, no `thinking_model` → single agent with
     `BuiltInPlanner(thinking_budget=-1)` (Gemini 2.5 dynamic thinking).
  B. Claude/OpenAI, no `thinking_model` → single agent, no planner.
  C. Any provider, `thinking_model` set → `_HeuristicRouter(fast, thinking,
     picker)` that picks between two agents via `_should_think(message)`.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

from google.adk.agents import LlmAgent
from google.adk.code_executors import BuiltInCodeExecutor
from google.adk.models import Claude, Gemini
from google.adk.models.lite_llm import LiteLlm
from google.adk.planners import BuiltInPlanner
from google.adk.tools import AgentTool
from google.adk.tools.load_artifacts_tool import load_artifacts_tool
from google.adk.tools.load_memory_tool import load_memory_tool
from google.adk.tools.preload_memory_tool import preload_memory_tool
from google.genai.types import ThinkingConfig

from adk.a2ui import A2uiToolConfig, make_a2ui_toolset
from adk.a2ui_surface_context import wrap_with_a2ui_surface_context
from adk.artifact_tools import retrieve_artifact
from adk.assessment_tools import build_assessment_tools
from adk.calc_tools import build_calc_tools
from adk.callbacks import (
    _handle_large_output,
    handle_unknown_tool,
    make_activity_document_injector,
    make_activity_document_loader,
    make_activity_image_injector,
    make_activity_image_loader,
    make_after_agent_response,
    make_before_agent,
    make_document_injector,
    make_document_loader,
    make_permission_enforcer,
    make_session_tracker,
)
from adk.checklist_tools import build_checklist_tools
from adk.checkpoint_tools import build_checkpoint_tools
from adk.citation_markers import make_marker_strip_callback
from adk.classroom_authority import build_classroom_authority_block
from adk.concept_steering import build_concept_steering_block
from adk.curriculum_retrieval import (
    build_curriculum_grounding_preamble,
    build_curriculum_retrieval_tool,
    build_sources_honesty_block,
)
from adk.document_links import build_document_links_block, make_document_link_guard, shared_document_ids
from adk.element_state import make_element_state_wrapper
from adk.group_talk_context import GroupTalkTurn, group_talk_applies, make_group_talk_wrapper
from adk.iframe_context import wrap_with_iframe_context
from adk.instruction_provider_chain import compose_instruction_providers
from adk.math_notation import build_calculation_hold_block, build_math_notation_block
from adk.mcp_observability import (
    compose_after_tool_callbacks,
    compose_before_tool_callbacks,
    make_mcp_after_tool_callback,
    make_mcp_before_tool_callback,
)
from adk.model_routing import activity_opts_into_smart
from adk.multimodal import activity_takes_photos, inject_image_input_preamble
from adk.praise_style import build_praise_block
from adk.proactive_greet import inject_opening_guidance, wrap_opening_guidance_per_turn
from adk.proactive_reactive import inject_reactive_guidance
from adk.proactive_telemetry import tag_proactive_span_from_callback_context
from adk.progress_context import compose_progress_context
from adk.resilient_llm import ResilientLlm
from adk.shared_conversation import build_shared_conversation_block
from adk.sim_author import attach_sim_screenshots, prune_stale_sim_reads, record_sim_usage
from adk.sim_control_tools import build_sim_control_tools, resolve_sim_control_level
from adk.superseded_drafts import collapse_superseded_drafts
from adk.svg_preview import attach_svg_preview, make_final_svg_guard
from adk.task_kind import build_task_kind_block
from adk.teacher_focus import build_ilo_precedence_block, inject_teacher_focus, resolve_active_config
from adk.teaching_precedence import build_tutor_notes_block, inject_framework_preamble_with_precedence
from adk.tools import resolve_mcp_tools, resolve_tools
from adk.tutor_identity import build_identity_block
from adk.tutor_resolution import resolve_teaching_context
from adk.workbench_affordances import TurnFills, make_workbench_affordances_wrapper, resolve_workbench_use
from auth.access_context import AccessContext
from auth.firebase_auth import User
from config import ucloud
from db.models import SkillConfig
from skills.platform import PLATFORM_OWNER_UID
from skills.skill_config import find_by_slug, get_skill
from tools.structured_extraction import structured_extraction_callback

logger = logging.getLogger(__name__)


# --- Model routing ---


def resolve_model(model_id: str, first_token_deadline_s: float | None = None) -> ResilientLlm | Claude | LiteLlm:
    """Create the correct ADK model wrapper for the given model ID.

    - `gemini-*` -> `ResilientLlm` over `Gemini(model=...)` members (Vertex AI
      via ADC). When `model_id` is the head of models.yaml `tutor_chain` (the
      platform default), the chain is the whole fail-over list; any other
      Gemini model is a chain of one — retries, no fail-over (1.1.142).
    - `claude-*` -> `Claude(model=...)` (Vertex AI Anthropic models)
    - `gpt-*` / `o3*` -> `LiteLlm(model="openai/...")` (requires OPENAI_API_KEY)
    - `ucloud/*` -> `LiteLlm` against UCloud AI's OpenAI-compatible endpoint
      (SDU, Denmark — see config/ucloud.py; no retry/fail-over wrapper yet)

    Raises:
        ValueError: If the model_id does not match a known provider prefix.
        RuntimeError: For a `ucloud/` model on a deploy without UCloud AI configured.
    """
    if model_id.startswith("gemini-"):
        chain = _gemini_chain_for(model_id)
        return ResilientLlm(
            chain=[Gemini(model=member) for member in chain],
            first_token_deadline_s=first_token_deadline_s,
            escalation_index=_escalation_index_for(chain),
        )
    if model_id.startswith("claude-"):
        return Claude(model=model_id)
    if model_id.startswith("gpt-") or model_id.startswith("o3"):
        return LiteLlm(model=f"openai/{model_id}")
    if model_id.startswith(ucloud.UCLOUD_PREFIX):
        missing = ucloud.missing_settings()
        if missing:
            raise RuntimeError(
                f"{model_id!r} needs UCloud AI, which this deploy has not configured "
                f"(missing {', '.join(missing)}; see docs/ops/runbooks/ucloud-ai.md)"
            )
        return LiteLlm(
            model=f"openai/{ucloud.served_name(model_id)}",
            api_base=ucloud.ucloud_base_url(),
            api_key=ucloud.ucloud_api_key(),
        )
    raise ValueError(f"Unsupported model: {model_id!r}")


def _gemini_chain_for(model_id: str) -> list[str]:
    """The ordered Gemini models a turn for `model_id` may be answered by.

    Retry, then fail over (1.1.142): `adk/resilient_llm.py` retries 429 / 5xx /
    first-token stalls and moves down this list only while the student has seen
    nothing. Fail-over applies to the PLATFORM DEFAULT only — a skill that pins
    a specific model asked for that model, and silently answering with another
    would make its chat-log rows and its cost lie. The members are bare `Gemini`
    instances on purpose: retries live in ONE layer, and stacking a retrying
    member under the wrapper multiplies attempts past the < 30 s budget.
    """
    try:
        from config.models import tutor_chain

        chain = tutor_chain()
    except Exception as exc:  # a broken registry must not take the model down with it
        logger.warning("tutor_chain unavailable (%s) — %s runs without fail-over", exc, model_id)
        return [model_id]
    if chain and chain[0] == model_id:
        return chain
    return [model_id]


def _escalation_index_for(chain: list[str]) -> int | None:
    """Where in `chain` a hard turn starts (1.1.142 M3), or `None`.

    The smart tier (`config.models.smart_model()`) when it is a member of the
    fail-over chain other than its head — i.e. only for the platform default,
    the same rule as fail-over and for the same reason: a skill that pins a
    model asked for that model. A chain of one never escalates. The smart tier
    must already be in `tutor_chain` (registered, Gemini, validated) — this adds
    no second place to configure a model.
    """
    if len(chain) < 2:
        return None
    try:
        from config.models import smart_model

        smart = smart_model()
    except Exception as exc:  # a broken registry must not take the model down with it
        logger.warning("smart tier unavailable (%s) — %s runs without escalation", exc, chain[0])
        return None
    return chain.index(smart) if smart in chain[1:] else None


def _apply_activity_model_tier(model: object, active_cfg: object) -> None:
    """Opt the agent's model into the smart tier when the activity says so
    (`modelTier: smart`, 1.1.142 M3 — researcher-set). No-op for any model that
    cannot escalate (a pinned model, a non-Gemini provider, a chain of one), so
    an opted-in activity running a pinned skill keeps its pin."""
    if isinstance(model, ResilientLlm) and model.escalation_index is not None:
        model.opt_in_smart = activity_opts_into_smart(active_cfg)


# --- Name sanitisation ---
# ADK's LlmAgent name validator requires `^[a-zA-Z_][a-zA-Z0-9_]*$`. Skill
# IDs default to UUIDs (contain hyphens) and may start with a digit; kebab-
# case names also have hyphens. Sanitize once at the factory boundary.

_VALID_IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _safe_agent_name(skill_id: str) -> str:
    safe = skill_id.replace("-", "_")
    if not safe:
        return "s_"
    if not (safe[0].isalpha() or safe[0] == "_"):
        safe = "s_" + safe
    if not _VALID_IDENT.match(safe):
        safe = re.sub(r"[^a-zA-Z0-9_]", "_", safe)
    return safe


# --- Thinking strategy ---

# Keywords that suggest a user message warrants deeper reasoning. Kept short
# and boring on purpose: false positives route to the better model, the cost
# of being wrong is a few extra tokens — we prefer a high recall heuristic.
THINK_KEYWORDS = frozenset(
    {
        "analyze",
        "analyse",
        "reason",
        "compare",
        "evaluate",
        "plan",
        "design",
        "debug",
        "explain",
        "derive",
        "prove",
    }
)


def _should_think(message: str) -> bool:
    """Heuristic: does this message warrant the thinking model?

    Rules (any one triggers thinking):
      - length > 280 chars (beyond a typical one-liner)
      - contains any THINK_KEYWORDS word
      - has >=2 question marks (compound / multi-part question)
    """
    if len(message) > 280:
        return True
    if message.count("?") >= 2:
        return True
    tokens = {t.strip(".,!?:;").lower() for t in message.split()}
    return bool(tokens & THINK_KEYWORDS)


#: Env var that overrides the default Gemini thinking budget (Tier A).
#: Unset/blank → 0 (thinking off). Set it to -1 to opt IN to Gemini's
#: unbounded dynamic thinking. See ``_resolve_thinking_budget``.
THINKING_BUDGET_ENV = "AIPLA_THINKING_BUDGET"

#: Fallback when ``AIPLA_THINKING_BUDGET`` is absent or unparseable.
#: ``0`` (thinking off), NOT ``-1`` (unbounded) — see the rationale in
#: ``_resolve_thinking_budget``.
DEFAULT_THINKING_BUDGET = 0


def _resolve_thinking_budget() -> int:
    """Thinking-token budget for the default (Tier A) Gemini planner.

    ``ThinkingConfig.thinking_budget`` semantics:
      * ``-1`` — Gemini's *dynamic* thinking: the model decides how much to
        think per request. Unbounded; can add many seconds of pre-first-token
        latency on hard prompts (the 19-36s turns in the 2026-06-23 demo).
      * ``0``  — thinking OFF: fastest first token (valid on 2.5/3.5 *Flash*;
        Pro requires >= 128).
      * ``N>0`` — cap thinking to ~N tokens: bounded latency, some reasoning.

    Read from ``AIPLA_THINKING_BUDGET`` so an environment can trade latency
    against depth WITHOUT a code change or re-seed.

    **Defaults to 0 (thinking off), not -1 (unbounded)** — changed 2026-08-12
    by ACCESS-1 M0. All three deployed environments already set ``=0`` via
    ``cloudbuild.yaml``, so this changes no deployed behaviour; what it changes
    is the behaviour of everything that *isn't* that pipeline. Cloud Run jobs,
    scripts, tests and local processes inherit no env var, and were therefore
    silently running the most expensive setting the knob has. Unbounded thinking
    is a thing you should have to ask for, on a public domain especially.

    This is the simplest dynamic knob; per-skill and per-turn (difficulty-
    routed) budgets are the natural next steps — see the design note.
    """
    raw = os.environ.get(THINKING_BUDGET_ENV)
    if raw is None or raw.strip() == "":
        return DEFAULT_THINKING_BUDGET
    try:
        return int(raw)
    except ValueError:
        logger.warning(
            "%s=%r is not an integer; falling back to %d (thinking off)",
            THINKING_BUDGET_ENV,
            raw,
            DEFAULT_THINKING_BUDGET,
        )
        return DEFAULT_THINKING_BUDGET


def _planner_for(skill_config: SkillConfig) -> BuiltInPlanner | None:
    """Return a BuiltInPlanner for Gemini skills with no thinking_model.

    - Gemini + no thinking_model: `BuiltInPlanner` with the budget from
      `_resolve_thinking_budget()` (default 0 = thinking off; set
      `AIPLA_THINKING_BUDGET=-1` to opt in to unbounded dynamic thinking).
    - Claude / OpenAI: BuiltInPlanner is Gemini-specific; return None.
    - thinking_model set: routing happens in Python via _HeuristicRouter;
      the single-agent case doesn't apply, so return None here.
    """
    if skill_config.skill_metadata.thinking_model is not None:
        return None
    if not skill_config.skill_metadata.model.startswith("gemini-"):
        return None
    budget = skill_config.skill_metadata.thinking_budget
    if budget is None:
        budget = _resolve_thinking_budget()
    return BuiltInPlanner(
        thinking_config=ThinkingConfig(
            thinking_budget=budget,
            include_thoughts=bool(skill_config.skill_metadata.include_thoughts and budget != 0),
        )
    )


@dataclass
class _HeuristicRouter:
    """Wraps two agents (`fast` and `thinking`) and a picker heuristic.

    Not itself an ADK Agent — the SSE endpoint calls `pick_agent(message)`
    to choose which agent to hand to the Runner for a given turn.
    """

    fast: LlmAgent
    thinking: LlmAgent
    picker: Callable[[str], bool]

    def pick_agent(self, message: str) -> LlmAgent:
        return self.thinking if self.picker(message) else self.fast


# --- Model-aware search tool wiring ---


def _resolve_search_tools(
    tool_names: list[str],
    tool_configs: dict,
) -> list:
    """Return search AgentTools for a skill — one or two sub-agents as needed.

    All models (Gemini, Claude, OpenAI) use the sub-agent pattern so the root
    agent never has grounding built-ins alongside FunctionTools (400 INVALID_ARGUMENT).
    ADK tracks this as TODO(b/448114567) and will remove the workaround when fixed upstream.

    google_search and VertexAiSearchTool use incompatible API-level tool types
    (google_search vs retrieval) and cannot share an agent, so each gets its own:
      - google_search → GoogleSearchAgentTool (ADK-native, propagates grounding metadata)
      - ai_search     → AgentTool(enterprise_search_agent, propagate_grounding_metadata=True)
      - both          → two AgentTools, both returned
    """
    from google.adk.tools.google_search_agent_tool import GoogleSearchAgentTool

    from tools.search_agent import create_enterprise_search_agent, create_web_search_agent

    wants_web = "google_search" in tool_names
    wants_enterprise = "ai_search" in tool_names

    if not (wants_web or wants_enterprise):
        return []

    result = []
    if wants_web:
        result.append(GoogleSearchAgentTool(create_web_search_agent()))
    if wants_enterprise:
        datastore_id: str | None = (tool_configs.get("ai_search") or {}).get("datastore_id")
        if datastore_id:
            result.append(AgentTool(create_enterprise_search_agent(datastore_id), propagate_grounding_metadata=True))
        else:
            logger.warning("ai_search tool requested but no datastore_id in tool_configs; skipping enterprise search")
    return result


def _resolve_code_executor(
    tool_names: list[str],
    model_id: str,
) -> tuple[BuiltInCodeExecutor | None, list]:
    """Return (code_executor, extra_tools) for a skill's code execution needs.

    Gemini agents: BuiltInCodeExecutor attached directly to the LlmAgent.
    Claude/OpenAI agents: AgentTool wrapping a Gemini CodeAgent sub-agent.

    Returns:
        (executor, tools) — executor is None when model is non-Gemini or no
        code_execution tool requested; tools is empty for Gemini agents.
    """
    if "code_execution" not in tool_names:
        return None, []

    if model_id.startswith("gemini-"):
        return BuiltInCodeExecutor(), []

    from tools.code_execution.agent import create_code_agent

    return None, [AgentTool(create_code_agent())]


def _request_has_image_part(llm_request: object) -> bool:
    """True if any content part in the request carries image bytes — a 1.1.7
    photo upload, the solution element's photo/drawing (1.1.48), or an injected
    activity image (1.1.44). Used to decide whether to strip grounding built-ins,
    which Gemini rejects alongside non-text input."""
    for content in getattr(llm_request, "contents", None) or []:
        for part in getattr(content, "parts", None) or []:
            blob = getattr(part, "inline_data", None)
            mime = getattr(blob, "mime_type", "") if blob is not None else ""
            if (mime or "").startswith("image/"):
                return True
            # An svg-illustrator preview rides INSIDE its function response
            # (adk/svg_preview.py) — multimodal for Gemini's purposes too.
            fr = getattr(part, "function_response", None)
            for fr_part in getattr(fr, "parts", None) or []:
                fr_blob = getattr(fr_part, "inline_data", None)
                if (getattr(fr_blob, "mime_type", "") or "").startswith("image/"):
                    return True
    return False


def _strip_grounding_tools(llm_request: object) -> int:
    """Drop grounding built-ins (Vertex RAG ``retrieval`` + ``google_search``)
    from a request's tool list; return how many were removed. FunctionTools
    (``function_declarations``) and everything else are kept, so the only effect
    is to disable curriculum grounding for this one (multimodal) turn — Gemini
    400s otherwise. Defensive ``getattr`` throughout: non-Gemini requests simply
    have no such typed tools and pass through unchanged."""
    config = getattr(llm_request, "config", None)
    tools = getattr(config, "tools", None) if config is not None else None
    if not tools:
        return 0
    kept = [
        t
        for t in tools
        if not (
            getattr(t, "retrieval", None)
            or getattr(t, "google_search", None)
            or getattr(t, "google_search_retrieval", None)
        )
    ]
    removed = len(tools) - len(kept)
    if removed:
        config.tools = kept
    return removed


# --- Agent factory ---


def create_agent(
    skill_config: SkillConfig,
    user: User,
    *,
    activity_id: str | None = None,
    access_context: AccessContext | None = None,
    student_language: str | None = None,
    devices_present: int = 0,
    _seen: set[str] | None = None,
    _delegated: bool = False,
    _model_override: str | None = None,
    _planner_override: BuiltInPlanner | None = None,
) -> LlmAgent:
    """Build an ADK LlmAgent from a SkillConfig + authenticated User.

    - `name` = sanitized `skill_id` (ADK rejects hyphens)
    - `instruction` = `skill_config.instructions` (Agent Skills spec field)
    - `tools` resolved from `skill_metadata.tools` (unknowns skipped+logged)
    - `sub_agents` recursed from `skill_metadata.sub_skills` (skill IDs
      looked up via `skills.skill_config.get_skill`); cycle-detected via
      the private `_seen` set.
    - `before_tool_callback` = `make_permission_enforcer(user.email, user.domain)`

    Args:
        _seen: internal. Set of skill IDs already on the current call stack,
            used to detect cycles. Callers should leave as None.
        _delegated: internal. True when this agent is built as another skill's
            ``agent_tools`` AgentTool: it answers the parent agent, never the
            student, so the student-facing blocks (persona identity, shared
            conversation, classroom authority) are left out. A ``sub_skills``
            agent takes over the conversation, so it keeps them.
        _model_override: internal. When building router sub-agents,
            _create_router_sub_agent uses this to swap the model without
            duplicating the recursion logic.
        _planner_override: internal. Same deal for the planner — None means
            "use _planner_for(skill_config)".

    Raises:
        ValueError: if a sub-skill cycle is detected.
    """
    seen = set(_seen) if _seen else set()
    if skill_config.skill_id in seen:
        raise ValueError(
            f"Sub-skill cycle detected: {skill_config.skill_id!r} already on the resolution stack {seen!r}"
        )
    seen.add(skill_config.skill_id)
    # Student-facing prompt blocks: only for an agent a student actually talks to.
    _talks_to_student = bool(user.group_id) and not _delegated

    # ALS-1 M0: the activity whose teacher-focus / materials / interaction-style
    # shape THIS agent. When the caller passes an explicit ``act-…`` id (the
    # student opened a specific activity), that selects the config; otherwise we
    # fall back to ``skill_config.skill_id`` — the legacy welding, which keeps
    # every existing call site (sub-agents, skills with no activity) unchanged.
    _activity_id = activity_id or skill_config.skill_id

    md = skill_config.skill_metadata
    effective_model = _model_override or md.model
    model = resolve_model(effective_model, first_token_deadline_s=md.first_token_deadline_s)
    # Default tools every skill gets (unless opted out via
    # `tool_configs.defaults.<flag>: false` in SKILL.md):
    #   load_artifacts_tool  - LLM-driven artifact retrieval (legacy path; the
    #                          before_model_callback in callbacks.py also
    #                          eager-injects docs on resumed sessions).
    #   retrieve_artifact    - keyword/section search inside a known artifact.
    #   load_memory_tool     - LLM-driven semantic search over the Vertex
    #                          memory bank (cross-session recall).
    #   preload_memory_tool  - auto-fetches relevant memories before the LLM
    #                          turn (same memory bank). Pairs with
    #                          load_memory_tool: preload primes context,
    #                          load_memory follows up for deeper queries.
    #
    # AIPLA 2026-05-21 — these were always-on regardless of `tools: []`,
    # mirroring the A2UI anti-pattern fixed in upstream-feedback #22. For
    # chat-only skills (problem-set-hints) the model invokes them gratuitously
    # ("Tool: load_artifacts" chips in the chat) without value. Defaults
    # block in tool_configs controls per-skill opt-out. See upstream-feedback #25.
    #
    # AIPLA 2026-06-17 — memory tools now default OFF. Cross-session recall is
    # foreclosed by anonymous group IDs (ADR-001 — we deliberately cannot follow
    # individuals) and the Vertex memory bank is not populated (2026-10-08
    # correction: ag_ui_adk's idle-session sweep WAS a write path, on by
    # default, until adk/agui.py passed save_session_to_memory_on_cleanup=False.
    # Memory is keyed by the group uid across ALL its activities, so this
    # opt-in must stay off for students), so load_memory only ever
    # returned empty while costing prompt tokens + a per-turn preload fetch. All
    # shipped AIPLA skill templates already opt out; flipping the default removes
    # the footgun for new/inherited skills. The opt-in
    # (`tool_configs.defaults.memory: true`) is retained for upstream-template
    # parity / any future populated-memory deployment. See
    # docs/design/aipla/v2.0.0-handover/self-hosting-and-terraform-handover.md §7.
    defaults_cfg = (md.tool_configs or {}).get("defaults") or {}
    tools: list = []
    if defaults_cfg.get("artifacts", True):
        tools.append(load_artifacts_tool)
        tools.append(retrieve_artifact)
    if defaults_cfg.get("memory", False):
        tools.append(load_memory_tool)
        tools.append(preload_memory_tool)
    tools.extend(resolve_tools(md.tools, md.tool_configs))
    tools.extend(_resolve_search_tools(md.tools, md.tool_configs))
    tools.extend(resolve_mcp_tools(md.tool_configs))
    # 1.1.25 M3 — curriculum retrieval: attach a VertexAiRagRetrieval tool
    # scoped to the activity's cited materials (deny-by-default ACL — the
    # student never sees the open corpus, only their activity's allow-list).
    # resolve_active_config is the same Firestore path used by inject_teacher_focus
    # below; the double read is acceptable at agent-build-time (once per session).
    _active_cfg = resolve_active_config(_activity_id, group_tags=user.group_tags)
    _materials = _active_cfg.materials if _active_cfg else []
    # 1.1.142 M3 — an activity with `modelTier: smart` starts every turn on the smart tier.
    _apply_activity_model_tier(model, _active_cfg)
    # 1.1.151 F1d — session_key lets a doc the tutor cannot read be logged once
    # per (group/teacher, activity) rather than on every turn's rebuild.
    _curriculum_tool = build_curriculum_retrieval_tool(
        _materials,
        activity_id=_activity_id,
        session_key=f"{getattr(user, 'group_id', '') or user.uid}:{_activity_id}",
    )
    if _curriculum_tool is not None:
        tools.append(_curriculum_tool)
    # CONCEPT-1 M3 — chat-native checkpoint tools, built per session like the
    # curriculum tool above: the closures capture the resolved concept map +
    # the VERIFIED group identity, so group/activity are never model params.
    # No-op (empty list) unless the activity has a map AND the caller is an
    # anonymous-group student.
    tools.extend(build_checkpoint_tools(_active_cfg, user))
    # 1.1.62 M3 — chat-native checklist (ILO) tools, same construction and same
    # guarantees: group comes from the VERIFIED claim, never a model parameter.
    # No-op unless the activity has a checklist AND the caller is a student.
    tools.extend(build_checklist_tools(_active_cfg, user))
    # 1.1.152 M2 — the verifiable calculator. Unconditional, like the notation
    # preamble that tells every agent to use it (see adk/calc_tools.py).
    # M4 adds show_calculation, the visible card; the skill's calculationResults
    # decides whether the card holds the final value back (maths/card.py).
    tools.extend(
        build_calc_tools(
            _active_cfg,
            student_language=student_language,
            calculation_results=skill_config.calculation_results,
        )
    )
    # MULTI-SURFACE-A2UI M1 — read the skill's `tool_configs.a2ui` block so
    # the toolset emits `surface_id`/`update_mode` siblings alongside
    # `validated_a2ui_json`. Defaults (no a2ui block) preserve pre-M1
    # inline-in-chat behaviour. Invalid combinations (e.g. patch+chat)
    # raise here at agent-build time, not at the first tool call.
    #
    # AIPLA 2026-05-21 — A2UI is now opt-out via `tool_configs.a2ui.enabled
    # = false`. Skills wanting minimalist chat-only behaviour (e.g. AIPLA's
    # problem-set-hints) declare it and the toolset is not attached at
    # all — the model literally cannot see send_a2ui_json_to_client.
    # Default remains True so inherited template skills work unchanged.
    # See upstream-feedback #22.
    a2ui_cfg = A2uiToolConfig.from_tool_configs(md.tool_configs)
    if a2ui_cfg.enabled:
        tools.append(make_a2ui_toolset(config=a2ui_cfg))
    code_executor, code_tools = _resolve_code_executor(md.tools, effective_model)
    tools.extend(code_tools)
    planner = _planner_override if _planner_override is not None else _planner_for(skill_config)

    sub_agents: list[LlmAgent] = []
    for sub_id in md.sub_skills:
        sub = get_skill(sub_id)
        if sub is None:
            logger.warning(
                "sub-skill %r referenced by %r not found; skipping",
                sub_id,
                skill_config.skill_id,
            )
            continue
        sub_agents.append(create_agent(sub, user, access_context=access_context, _seen=seen))

    # AgentTool delegation (call-and-return): unlike `sub_skills` → `sub_agents`
    # (LLM transfer of control), each `agent_tools` skill is wrapped as an
    # AgentTool the parent CALLS like a function and gets the answer back from,
    # staying in control of its own turn. Lets a "hub" skill (manage-class)
    # consult a focused specialist (analytics-chat) and reuse its whole prompt +
    # tools + guardrails without copy-listing them. Same `_seen` cycle guard.
    for at_ref in md.agent_tools:
        # Resolve by document id first, then by platform slug — so a SKILL.md
        # template can reference a platform skill by its stable slug
        # (e.g. "analytics-chat") rather than a per-environment UUID.
        at_skill = get_skill(at_ref) or find_by_slug(PLATFORM_OWNER_UID, at_ref)
        if at_skill is None:
            logger.warning(
                "agent_tool %r referenced by %r not found; skipping",
                at_ref,
                skill_config.skill_id,
            )
            continue
        at_agent = create_agent(at_skill, user, access_context=access_context, _seen=seen, _delegated=True)
        # The wrapped agent's name becomes the tool's function name the hub LLM
        # selects on (and the frontend tool-call pill). Derive it from the
        # skill's human name (e.g. "analytics-chat" → "analytics_chat") rather
        # than the default sanitized-UUID skill_id, so tool selection is
        # reliable and the UI reads cleanly.
        at_agent.name = _safe_agent_name(at_skill.name)
        tools.append(AgentTool(at_agent))

    _before_agent = make_before_agent(
        skill_config.skill_id,
        tool_configs=md.tool_configs,
        access_context=access_context,
    )
    _session_tracker = make_session_tracker(user.uid, skill_config.skill_id, user.group_id)
    _document_loader = make_document_loader()
    _document_injector = make_document_injector()
    # 1.1.44 — twins of the document loader/injector for teacher-attached image
    # materials: copy the activity's images from the durable slot into the
    # session, then inline them as image Parts so the tutor SEES them. Reuses the
    # already-resolved _active_cfg (no extra Firestore read).
    _activity_image_loader = make_activity_image_loader(_active_cfg)
    _activity_image_injector = make_activity_image_injector(_active_cfg)
    # 1.1.87 — the third twin: a teacher's TASK material (kind="context"). Same
    # shape as the image pair, text instead of an image Part, sourced from the
    # doc's already-stored parsed content rather than a durable artifact slot.
    # This is what stops the tutor asking students to paste in a task it was
    # given, and stops it answering from a different paper's Question 5.
    _activity_doc_loader = make_activity_document_loader(_active_cfg)
    _activity_doc_injector = make_activity_document_injector(_active_cfg)

    async def _composed_before_agent(callback_context: object) -> None:
        # TTFT mark: ADK has finished its runner setup and is now invoking
        # our before_agent_callback. The gap from agent_factory_done →
        # runner_setup_done attributes ag_ui_adk wrap + ADK runner enter
        # + plugin setup — the second-largest unexplained cost the M1
        # baseline revealed. See docs/design/v6.1.0/ttft-optimization.md.
        from observability.timing import STAGE_RUNNER_SETUP_DONE, get_current_tracker

        get_current_tracker().mark(STAGE_RUNNER_SETUP_DONE)

        # Sprint PROACTIVE-SIM-REACTIVE M7: tag the OTel span with
        # tutor.proactive_kind when this invocation was triggered by a
        # proactive sentinel ([session_start] for Phase A or
        # [event_reactive:<kind>] for Phase B). Reads
        # callback_context.user_content (ADK's typed view of the latest
        # user message). No-op on regular student turns. Telemetry-only
        # — never raises.
        tag_proactive_span_from_callback_context(callback_context)

        _before_agent(callback_context)
        _session_tracker(callback_context)
        await _document_loader(callback_context)
        # 1.1.44 — copy the activity's image materials into this session (idempotent).
        await _activity_image_loader(callback_context)
        # 1.1.87 — same, for the activity's context (task) materials.
        await _activity_doc_loader(callback_context)

        # TTFT: mark the end of the synchronous before-agent chain. Show
        # a user-facing "Reading documents…" label only when the loader
        # actually loaded something (avoids flashing the label for 0ms
        # on chats with no docs attached).
        from adk.callbacks import _STATE_DOCS_LOADED
        from observability.timing import (
            STAGE_BEFORE_AGENT_DONE,
            get_current_tracker,
        )

        state = getattr(callback_context, "state", None)
        loaded = list(state.get(_STATE_DOCS_LOADED) or []) if state is not None else []
        label: str | None = None
        if loaded:
            suffix = "s" if len(loaded) != 1 else ""
            label = f"Reading {len(loaded)} document{suffix}…"
        get_current_tracker().mark(
            STAGE_BEFORE_AGENT_DONE,
            user_label=label,
            label_key="readingDocuments" if loaded else None,
            label_params={"count": len(loaded)} if loaded else None,
        )

    # TUTOR-5: what taught this turn, resolved once here and CARRIED to the
    # chat log, rather than re-derived at the emit site. Reuses `_active_cfg`,
    # already read above, so this costs no extra Firestore round-trip on the
    # chat path. `resolve_teaching_context` never raises.
    _teaching_ctx = resolve_teaching_context(
        _activity_id,
        group_tags=user.group_tags,
        cfg=_active_cfg,
    )

    # 1.1.133 M1/M2 — the tutor can act on the simulation, through a tool call.
    # Built only when the activity hosts a sim that declares `commands` AND the
    # tutor's approach admits at least one (its `sim_control` level). Otherwise
    # an empty list, so every other activity builds the tool list it built
    # before (passthrough). Needs `_teaching_ctx` for the level and the stamp,
    # which is why it is attached here rather than with the checklist tools.
    tools.extend(
        build_sim_control_tools(
            _active_cfg,
            user,
            level=resolve_sim_control_level(_teaching_ctx.framework_id),
            skill_id=skill_config.skill_id,
            teaching=_teaching_ctx,
        )
    )
    # 1.1.149 — whether the tutor can act on the sim, for the workbench block's
    # inventory line. Read off the tools actually built, not re-derived.
    _control_sim_available = any(getattr(t, "name", "") == "control_sim" for t in tools)
    # 1.1.133 M3 — assessment as a hidden tool call, on a sim that defines a
    # construct map, for a student session only. Empty list otherwise.
    tools.extend(build_assessment_tools(_active_cfg, user, skill_id=skill_config.skill_id, teaching=_teaching_ctx))

    # group-talk-to-tutor M0 — a `group_talk` approach (Accountable Talk) on a
    # class that records hears the group's last few minutes of talk. Resolved
    # once per request; the transcript itself is read per turn by the wrapper.
    # Students only: a teacher's own chat has no group to hear.
    _group_talk_turn = GroupTalkTurn()
    _group_talk_wrapper = make_group_talk_wrapper(
        applies=bool(user.group_id) and group_talk_applies(_teaching_ctx.framework_id, _teaching_ctx.class_id),
        group_id=user.group_id,
        observe=_group_talk_turn,
    )

    _after_agent_response = make_after_agent_response(
        user.uid,
        skill_config.skill_id,
        user.group_id,
        teaching=_teaching_ctx,
        group_talk=_group_talk_turn,
    )

    async def _composed_after_agent(callback_context: object) -> None:
        _after_agent_response(callback_context)
        await structured_extraction_callback(callback_context)

    # Sprint 2.12 (M2): pluggable budget enforcement. The before/after
    # model callback pair consults the registered enforcer pre-call,
    # raises BudgetExceededError on hard block (caught by AG-UI's
    # error translator), and reconciles the held projection with
    # realised usage post-call. No-ops when no enforcer is registered
    # OR the skill has no `tool_configs.budget` block — back-compat
    # with every existing skill.
    from adk.budget_config import BudgetConfig
    from budget import get_registered_enforcer
    from budget.callback import make_budget_callbacks

    _budget_before, _budget_after = make_budget_callbacks(
        get_registered_enforcer(),
        user=user,
        skill_id=skill_config.skill_id,
        budget_config=BudgetConfig.from_tool_configs(md.tool_configs),
    )

    async def _composed_before_model(callback_context: object, llm_request: object) -> None:
        # Document injector runs FIRST so docs are visible to the
        # budget projection (longer prompt = higher projected cost).
        # The injector predates the budget gate; if dropping a
        # participant here, see test_composed_before_model.py.
        await _document_injector(callback_context, llm_request)
        # 1.1.44 — inline the activity's teacher-attached images as image Parts
        # (after docs, before the budget gate so the projection sees them).
        await _activity_image_injector(callback_context, llm_request)
        # 1.1.87 — inline the activity's task materials as text, same placement and
        # for the same reason: the budget projection must see what we added.
        await _activity_doc_injector(callback_context, llm_request)
        # svg-illustrator: put the last render_svg_preview PNG inside its
        # function response so the drawing agent can see its own diagram. No-op
        # for every other agent. Before the image check below, so a preview
        # turn is treated as multimodal (adk/svg_preview.py).
        await attach_svg_preview(callback_context, llm_request)
        # sim-author: the same, for verify_sim's screenshots of a sim draft (adk/sim_author.py).
        await attach_sim_screenshots(callback_context, llm_request)
        # sim-author: shorten read_sim results of versions since replaced (and
        # repeat guide reads), before the budget gate projects this prompt's cost.
        await prune_stale_sim_reads(callback_context, llm_request)
        # 1.1.164 M1 — only the newest "Ask for feedback" draft of each writing
        # sheet stays whole; older drafts become one line. Fifteen drafts of one
        # sheet made the tutor ask for a fix the group had already made.
        collapse_superseded_drafts(llm_request)
        # 1.1.7 images need no injector: they arrive as native AG-UI
        # ImageInputContent parts that ag_ui_adk turns into ADK Parts in the
        # user event, so they're already in llm_request.contents (and replayed
        # from session history every turn). The budget gate sees them naturally.
        #
        # 1.1.48 — Gemini 400s ("grounding is not supported non-text input.
        # Remove the retrieval tool") when a grounding built-in (the curriculum
        # VertexAiRagRetrieval / google_search) rides alongside image input. The
        # solution element's photo/drawing, a 1.1.7 upload, or an injected
        # activity image all make THIS turn multimodal — strip the grounding
        # tools for it (per-turn: text turns keep grounding). The curriculum
        # *preamble* stays in the instruction, so grounding degrades gracefully
        # (curriculum_retrieval.py promises exactly this). Sibling case:
        # _resolve_search_tools dodges grounding-alongside-FunctionTools the
        # same way, via sub-agents.
        if _request_has_image_part(llm_request):
            removed = _strip_grounding_tools(llm_request)
            if removed:
                logger.info("stripped %d grounding tool(s) for an image turn (Gemini non-text incompat)", removed)
        await _budget_before(callback_context, llm_request)

    # 1.1.122 — strip Vertex's [rag-source-N] chunk labels from what the
    # student sees AND from what is stored/logged (see adk/citation_markers.py).
    _strip_markers_after = make_marker_strip_callback()
    # 1.1.147 M3c — a student is only ever handed an aitana://doc link to a
    # STUDENT-VISIBLE material; any other is reduced to plain text, on the
    # stream and in what is stored (see adk/document_links.py). Students only:
    # a teacher's chat has no document reader to open and nothing to protect.
    _doc_links_after = make_document_link_guard(shared_document_ids(_materials)) if user.group_id else None

    # svg-illustrator: an agent holding the drawing tools returns the last diagram
    # a tool produced and checked, never SVG it wrote itself (adk/svg_preview.py).
    _final_svg_guard = (
        make_final_svg_guard() if {"draw_physics_diagram", "render_svg_preview"} & set(md.tools) else None
    )

    _records_sim_usage = "verify_sim" in md.tools

    async def _composed_after_model(callback_context: object, llm_response: object) -> None:
        if _final_svg_guard is not None:
            await _final_svg_guard(callback_context, llm_response)
        if _records_sim_usage:
            await record_sim_usage(callback_context, llm_response)
        await _strip_markers_after(callback_context, llm_response)
        if _doc_links_after is not None:
            await _doc_links_after(callback_context, llm_response)
        await _budget_after(callback_context, llm_response)

    # M2B-BACKEND (MCP-APP-INTEGRATIONS): tag OTel spans on every MCP tool
    # call with mcp_app.server_id, and mcp_app.has_ui_resource=true when the
    # tool returned an EmbeddedResource carrying a UI app. Composed AFTER the
    # existing callbacks so permission-enforcer / large-output handlers keep
    # their override semantics; observability is purely additive.
    _before_tool = compose_before_tool_callbacks(
        make_permission_enforcer(user.email, user.domain),
        make_mcp_before_tool_callback(),
    )
    _after_tool = compose_after_tool_callbacks(
        _handle_large_output,
        make_mcp_after_tool_callback(),
    )

    _turn_fills = TurnFills()

    return LlmAgent(
        name=_safe_agent_name(skill_config.skill_id),
        model=model,
        # Chained InstructionProviders, applied LEFT-TO-RIGHT — each
        # wrapper's prompt block is appended in the order listed:
        #   * iframe-context (sprint 1.25): mcp_app_context.* block when
        #     an MCP App iframe pushed `ui/update-model-context`.
        #   * A2UI surface-context (sprint 2.10): a2ui_surface_context
        #     block when frontend SurfaceModels have active data OR a
        #     user dispatched an A2uiClientAction.
        # Each wrapper passes through unchanged when its respective
        # state is empty, so this is safe to apply unconditionally
        # for every skill. Adding a third wrapper later is just a
        # third argument here — no nesting to re-order.
        instruction=compose_instruction_providers(
            # Phase 1.I-PhA: when the skill opts into proactive greeting,
            # append the skill-author's `## Opening` guidance to the
            # instruction so the synthetic empty-message turn fired by
            # POST /api/sessions/{id}/greet produces a meaningful first
            # tutor turn. No-op when proactive_greet is False or the
            # opening template is empty. The block frames itself as
            # system context so the model treats it as opening guidance,
            # not student input. See
            # docs/design/aipla/v1.0.0-pilot/proactive-tutor.md.
            #
            # Phase 1.G-Ph2: substitute {teacher_focus} with the active
            # ActivityConfig.teaching_goal for this skill so the tutor's
            # Socratic scaffolding is shaped by the teacher's free-text
            # goal. No-op when the skill has no {teacher_focus} placeholder
            # OR when no config has been saved. LOCAL_MODE scope only —
            # Phase 3 will swap the constant (teacher, class) tuple for a
            # real Class-entity lookup.
            # Phase 1.1.2 Phase B: when the skill opts into proactive
            # sim-reactive turns, append the skill-author's `## Reactive
            # turn` guidance after the opening block. Composition order
            # matters: opening guidance lands first so the model sees
            # opening expectations before reactive expectations when both
            # flags are on. No-op when proactive_event_reactive is False
            # or the reactive_template is empty. The block frames itself
            # as system context so the model treats it as reactive
            # guidance, not student input. See
            # docs/design/aipla/v1.1.0-feedback/proactive-sim-reactive-tutor.md.
            inject_teacher_focus(
                inject_reactive_guidance(
                    inject_opening_guidance(
                        # 1.1.91 M1: the activity's TEACHING APPROACH (e.g.
                        # ESRU) — how the tutor teaches, rendered from the
                        # approach's constructs and editable by a researcher
                        # in-app. Passthrough when no `framework_id` is set.
                        #
                        # 1.1.111: this no longer wraps an interaction-style
                        # call, because there is no longer a standalone one.
                        #
                        # Tone used to be a SECOND, independent axis, chosen on a
                        # persona or an activity by someone who could not see the
                        # approach it would land beside. The two contradicted
                        # each other in production: on 2026-09-11, three of ten
                        # live assignments carried a real clash — mikkel ran
                        # `concise` ("do not end with a follow-up question")
                        # against ESRU, 23 of whose 42 moves are ask-moves, and
                        # frida and sofie ran `warm` ("offer a gentle hint before
                        # asking anything") against Accountable Talk and POE,
                        # both elicit-first.
                        #
                        # Nesting framework outside style made pedagogy win at
                        # RUNTIME, which was the right call and not a fix: the
                        # assembled prompt still carried both instructions and
                        # left the model to referee them.
                        #
                        # The register is now a property OF the approach
                        # (`TeachingFramework.register`), rendered after the
                        # moves by `build_framework_instruction` — chosen once,
                        # by whoever owns the approach, in the same preview as
                        # the moves it has to live with.
                        #
                        # 1.1.141 M1: followed IMMEDIATELY by the precedence
                        # block — the activity says what to learn, the approach
                        # says how to teach. Only when a preamble was composed,
                        # so a framework-less turn stays byte-identical.
                        inject_framework_preamble_with_precedence(
                            # Phase 1.1.7: when the skill opts into image
                            # upload, append the shared image-input guidance
                            # (units-loop / no-solve / privacy) right after
                            # the SKILL.md body. Innermost so it sits closest
                            # to the body it extends; passthrough when
                            # multimodal_input is False. Centralised rather
                            # than inlined per-SKILL.md — originally forced by
                            # the 10k body cap (problem-set-hints sat at 9,876
                            # of it). The cap is 25k since 2026-08-06, so this
                            # is now a DRY choice rather than a workaround:
                            # one place to edit the units-loop guidance.
                            inject_image_input_preamble(
                                # 1.1.25 M3: when the activity has cited materials,
                                # append a grounding preamble (cite origin, prefer
                                # curriculum content, "no source" on miss). Pure
                                # function; uses MaterialRef.origin cached at
                                # citation time — no extra Firestore read.
                                # 1.1.62 M3b: the teacher's ILOs land AFTER the
                                # curriculum preamble, deliberately. The
                                # convention here is "later instruction wins"
                                # (see inject_interaction_style_preamble), and
                                # {teacher_focus} substitutes INSIDE the body —
                                # i.e. already before this preamble, which is the
                                # weak position. That is the mechanism behind
                                # "the chat forces curriculum goals, not my ILOs":
                                # the curriculum preamble held the last word.
                                skill_config.instructions
                                + build_curriculum_grounding_preamble(_materials)
                                # 1.1.132 — what the tutor can actually read.
                                + build_sources_honesty_block(_materials, has_activity=_active_cfg is not None)
                                # 1.1.147 M3c — the docIds of STUDENT-VISIBLE
                                # materials, so the tutor can link what it
                                # names. Students only; "" when nothing is
                                # shared. The guard on the way out
                                # (_doc_links_after) is the control, not this.
                                + (build_document_links_block(_active_cfg) if user.group_id else "")
                                + build_ilo_precedence_block(_active_cfg)
                                # 1.1.168 M1 — explore vs solve task kind ("" when unset).
                                + build_task_kind_block(_active_cfg)
                                # 1.1.141 M3 — pedagogy/persona lines moved out
                                # of the teaching goal reach the tutor ONLY when
                                # no approach is teaching. "" otherwise, and ""
                                # for every activity without notes.
                                + build_tutor_notes_block(_active_cfg, _teaching_ctx.framework_id)
                                # 1.1.70 M1 — what this GROUP has already been
                                # recorded as doing. Both summaries were
                                # written, exported and unit-tested in 1.1.62 /
                                # CONCEPT-1 and never wired, so the tutor only
                                # ever learned about progress by ASKING, and
                                # what came back could not be told apart from
                                # work it had watched happen. That is the
                                # "Jonas forgot everything, then claimed to
                                # remember" report.
                                #
                                # They land AFTER the ILO block on the same
                                # "later instruction wins" convention: the ILOs
                                # say what the outcomes are, these say where
                                # the group has got to, and the second has to
                                # be able to redirect the first away from a
                                # wrap-up. Empty string when the group has no
                                # recorded progress, so an untouched activity
                                # composes byte-identically to before.
                                + compose_progress_context(_active_cfg, user)
                                # CONCEPT-2 M0 — the map as a BOUNDARY and a
                                # FRONTIER. Everything above tells the tutor
                                # what the map contains and where the group has
                                # got to; nothing told it the map was a limit,
                                # or what to do next with it. "Tutors stray
                                # from the lesson plans despite keeping
                                # character" (M, 2026-09-25) is that gap.
                                #
                                # Last of the concept blocks on the same "later
                                # instruction wins" convention: it has to be
                                # able to redirect the statuses above (a
                                # finished map means consolidate, not wrap up)
                                # and it deliberately licenses a brief
                                # excursion rather than forbidding one — see
                                # adk/concept_steering.py. Empty for an
                                # activity with no map and for any caller who
                                # is not a group student.
                                + build_concept_steering_block(_active_cfg, user)
                                # Teacher feedback 2026-08-21 items 17 + 18 —
                                # "we do not like asterisks used as
                                # multiplication signs" and "it doesn't work
                                # that it says position = 0,2*tid". How the
                                # platform writes maths is a house style, so
                                # this is UNCONDITIONAL: no skill flag to
                                # forget, and coverage is provable rather than
                                # assumed. Last in the chain on the file's
                                # "later instruction wins" convention — it is a
                                # formatting rule and must not be overridden by
                                # a body that predates it.
                                + build_math_notation_block()
                                # BENCH-2 / JB 2026-09-29 "Mikkel was too
                                # sycophantic": stock praise opened nearly every
                                # dialogue, whatever the approach — the model's
                                # habit, so house style, UNCONDITIONAL like the
                                # notation block. See adk/praise_style.py.
                                + build_praise_block()
                                # 1.1.152 M4 — how the calculation card behaves
                                # on a skill that holds results back. Keyed on
                                # the SAME skill field as the tool's mode, so
                                # they cannot disagree; "" on every other skill.
                                + build_calculation_hold_block(skill_config.calculation_results)
                                # 1.1.126 — the name the student SEES, from the
                                # same resolution the chat log stamps. Students
                                # only: the persona renders in the anonymous-group
                                # chat, and a teacher co-pilot must not be told
                                # it is "Sofie".
                                + (build_identity_block(_teaching_ctx.persona_id) if _talks_to_student else "")
                                # 1.1.145 — the conversation is shared by N
                                # screens on one group code, and the tutor
                                # reads all of them. Without this it told a
                                # seminar student it could "only see what you
                                # write". Empty for one device and for anyone
                                # not on a group code (byte-identical prompt).
                                + (build_shared_conversation_block(devices_present) if _talks_to_student else "")
                                # 1.1.151 F5 — breaks, leaving, deadlines and
                                # grades are the teacher's; students only.
                                + (build_classroom_authority_block() if _talks_to_student else ""),
                                # The photo student view switches the camera on
                                # for any skill, so it gets the guidance too.
                                skill_config.multimodal_input or activity_takes_photos(_active_cfg),
                            ),
                            _activity_id,
                            group_tags=user.group_tags,
                        ),
                        proactive_greet=skill_config.proactive_greet,
                        opening_template=skill_config.opening_template,
                        # 1.1.72 — the greet turn is the ONE turn generated
                        # with no conversational context, and it was composed
                        # without the activity. So the tutor opened by asking
                        # what the student would like to explore, for an
                        # activity whose topic the teacher had set. The config
                        # is resolved a dozen lines above; this is the whole
                        # fix. None (no saved activity) composes as before.
                        cfg=_active_cfg,
                    ),
                    proactive_event_reactive=skill_config.proactive_event_reactive,
                    reactive_template=skill_config.reactive_template,
                ),
                _activity_id,
                # Phase 3: resolve the teacher's goal from THIS student's
                # verified group→class binding, not the LOCAL_MODE stub.
                group_tags=user.group_tags,
                # The student's DA | EN choice, sent with this turn. The agent
                # is rebuilt per request, so a build-time value is per-turn.
                student_language=student_language,
            ),
            wrap_with_iframe_context,
            # 1.1.127 — the opening block is kept only on the [session_start]
            # turn (see adk/proactive_greet.py). After the iframe wrapper, which
            # must receive the base STRING; this one resolves either form.
            wrap_opening_guidance_per_turn,
            # 1.1.69 M1+M2 — the server's own reading of what the student has
            # actually FILLED IN, composed per TURN from the same session state
            # the iframe-context block above dumps raw.
            #
            # It lands AFTER that block deliberately, on this file's "later
            # instruction wins" convention: the raw JSON is evidence, this is
            # the reading of it, and the reading has to carry the counts for the
            # elements that pushed NOTHING. That is the whole fix — an untouched
            # table writes no state at all, so it was previously invisible in a
            # way indistinguishable from having no table.
            #
            # It must stay a wrapper here rather than a string composed above:
            # fill-state changes mid-session, and the element MANIFEST omits
            # values precisely because it is built once.
            # group_id + activity_id so the wrapper can read the group's TABLE
            # STORE per turn instead of the client's pushed mirror. Without them
            # it silently degrades to mirror-only, which is the bug, so they are
            # passed here rather than left to a default.
            make_element_state_wrapper(
                _active_cfg,
                group_id=user.group_id,
                activity_id=_activity_id,
                observe=_turn_fills.observe,
            ),
            # 1.1.149 — the tutor SENDS the student to the workbench. Inventory
            # (the sim first — the manifest never listed it), a referral rule
            # with recognisable triggers, and a deterministic nudge after K
            # tutor turns with no referral. After the fill-state block, so it is
            # the last workbench text the model reads and comes after the
            # framework preamble (later instruction wins). It reads that block's
            # observation for this turn through `_turn_fills` rather than the
            # store a second time. `""` for an activity with no sim and no
            # element, so those compose byte-identically. NOT inside
            # {teacher_focus}: that is the weak position 1.1.62 already lost in.
            make_workbench_affordances_wrapper(
                _active_cfg,
                policy=resolve_workbench_use(_teaching_ctx.framework_id),
                control_sim=_control_sim_available,
                turn_fills=_turn_fills,
                group_id=user.group_id,
                activity_id=_activity_id,
            ),
            # group-talk-to-tutor M0 — last of the teaching blocks, so the
            # group's own words are the nearest thing to the reply. Returns the
            # base unchanged when the gate is off (byte-identical prompt).
            _group_talk_wrapper,
            wrap_with_a2ui_surface_context,
        ),
        description=skill_config.description,
        tools=tools,
        sub_agents=sub_agents,
        planner=planner,
        code_executor=code_executor,
        before_agent_callback=_composed_before_agent,
        before_model_callback=_composed_before_model,
        after_agent_callback=_composed_after_agent,
        after_model_callback=_composed_after_model,
        before_tool_callback=_before_tool,
        after_tool_callback=_after_tool,
        on_tool_error_callback=handle_unknown_tool,
    )


def create_agent_with_thinking(
    skill_config: SkillConfig,
    user: User,
    *,
    activity_id: str | None = None,
    access_context: AccessContext | None = None,
    student_language: str | None = None,
    devices_present: int = 0,
) -> LlmAgent | _HeuristicRouter:
    """Dispatch to the three-tier thinking strategy.

    - thinking_model unset → single `create_agent(...)` (planner may be
      attached for Gemini via `_planner_for`).
    - thinking_model set → two agents built (fast from `metadata.model`,
      thinking from `metadata.thinking_model`), wrapped in `_HeuristicRouter`.

    ``activity_id`` (ALS-1 M0) selects the specific activity whose teacher-focus
    shapes the agent; ``None`` falls back to the skill id (legacy welding).

    See module docstring for the three tiers in full.
    """
    md = skill_config.skill_metadata
    if md.thinking_model is None:
        return create_agent(
            skill_config,
            user,
            activity_id=activity_id,
            access_context=access_context,
            student_language=student_language,
            devices_present=devices_present,
        )

    # Tier 3: two agents + picker. Build both via the same recursive factory
    # so sub-skills/tools/callbacks stay wired identically.
    fast = create_agent(
        skill_config,
        user,
        activity_id=activity_id,
        access_context=access_context,
        student_language=student_language,
        devices_present=devices_present,
    )
    thinking = create_agent(
        skill_config,
        user,
        activity_id=activity_id,
        access_context=access_context,
        student_language=student_language,
        devices_present=devices_present,
        _model_override=md.thinking_model,
        _planner_override=None,
    )
    return _HeuristicRouter(fast=fast, thinking=thinking, picker=_should_think)
