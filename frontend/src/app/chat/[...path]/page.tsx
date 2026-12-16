"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { use, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivitySheetButton } from "@/components/chat/ActivitySheetButton";
import { AutoReadToggle } from "@/components/chat/AutoReadToggle";
import { ChatMessageList } from "@/components/chat/ChatMessageList";
import type { PersonaSummary } from "@/components/chat/MessageBubble";
import { ResumeWelcomeBanner } from "@/components/chat/ResumeWelcomeBanner";
import { CallTeacherButton } from "@/components/chat/CallTeacherButton";
import { ImageStagingRow, ImageUploadButtons, PhotoCaptureButton } from "@/components/chat/ImageComposer";
import { useImageAttachments, MAX_IMAGES } from "@/hooks/useImageAttachments";
import { VoiceComposerControls } from "@/components/chat/VoiceComposerControls";
import { SymbolStrip, SymbolStripToggle, useSymbolStrip } from "@/components/chat/SymbolStrip";
import { insertAtCaret, restoreCaret } from "@/lib/insertAtCaret";
import { LessonRecordingPanel } from "@/components/chat/LessonRecordingPanel";
import { BusyNotice } from "@/components/chat/BusyNotice";
import type { SegmentedRecorder } from "@/lib/audioCapture";
import { useVoiceConfig } from "@/hooks/useVoiceConfig";
import type { DocTabData } from "@/components/doc-browser/DocTab";
import { DocListView } from "@/components/doc-browser/DocListView";
import { DocTabsBar } from "@/components/doc-browser/DocTabsBar";
import { UploadDropZone } from "@/components/doc-browser/UploadDropZone";
import type { ParsedDocument } from "@/hooks/useDocBrowser";
import {
  isAnonymousGroupAuthMode,
  PREVIEW_CODE_PREFIX,
  readEndedGroupSession,
  readStoredGroupSession,
} from "@/lib/anonymousGroupAuth";
import { useAuth } from "@/contexts/AuthContext";
import { useOptionalAnonymousGroupAuth } from "@/contexts/AnonymousGroupAuthProvider";
import type { User } from "@/lib/firebase";
import { useSkillAgent, type StreamError } from "@/hooks/useSkillAgent";
import { useSkillMeta } from "@/hooks/useSkillMeta";
import { useUserSkills } from "@/hooks/useUserSkills";
import { useSessionMessages } from "@/hooks/useSessionMessages";
import { useGroupPulse } from "@/hooks/useGroupPulse";
import { useGroupSession } from "@/hooks/useGroupSession";
import { Loader2 } from "lucide-react";
import { useEnteredViaResume } from "@/hooks/useEnteredViaResume";
import { useSessionDocuments } from "@/hooks/useSessionDocuments";
import { useStableThreadId } from "@/hooks/useStableThreadId";
import { useProactiveGreet } from "@/lib/proactiveGreet";
import { LanguageSwitch } from "@/components/site/LanguageSwitch";
import { useStudentLanguage, useUserLocale } from "@/i18n/userLocale";
import { detectLanguageRequest } from "@/lib/languageRequest";
import {
  HumanToolEventsProvider,
  useSyncMessageCount,
  useSeedRestoredInteractions,
  type HumanToolEvent,
} from "@/hooks/useHumanToolEvents";
import { fetchWithAuth } from "@/lib/apiClient";
import { computeIncludedDocIds } from "@/lib/docContext";
import type { EncodedImage } from "@/lib/imageResize";
import { notifySessionsChanged, subscribeSessionsChangedDetailed } from "@/lib/sessionEvents";
import { useSkillSessions } from "@/hooks/useSkillSessions";
import { useSlugResolution } from "@/hooks/useSlugResolution";
import { SkillSessionPanel } from "@/components/chat/SkillSessionPanel";
import DocumentHistoryPanel from "@/components/chat/DocumentHistoryPanel";
import { SkillsBar } from "@/components/navigation/SkillsBar";
import { UiFeedback } from "@/components/UiFeedback";
import {
  ProactiveSimProvider,
  useSetProactiveSimWiring,
} from "@/contexts/ProactiveSimContext";
import { AGUIProvider } from "@/providers/AGUIProvider";
import {
  SurfaceRegistryProvider,
  useClearSurfacesOnSessionChange,
  useSurfaceState,
} from "@/providers/SurfaceRegistry";
import { A2UISurfaceMount } from "@/components/protocols/A2UISurfaceMount";
import { DocumentPanel } from "@/components/document/DocumentPanel";
import { LatencyHUD } from "@/components/dev/LatencyHUD";
import { WorkspaceShell } from "@/components/workspace/WorkspaceShell";
import { type ChecklistItem, type ChecklistItemState } from "@/components/workspace/ProgressChecklist";
import { type TableElementDef } from "@/components/workspace/WorkbenchTable";
import { type ChartElementDef } from "@/components/workspace/WorkbenchChart";
import { type CalculatorElementDef } from "@/components/workspace/WorkbenchCalculator";
import { type NoteElementDef } from "@/components/workspace/WorkbenchNote";
import { type WritingElementDef } from "@/components/workspace/WorkbenchWriting";
import { type ActivityArtefact } from "@/components/workspace/GenericArtefactFrame";
import type { ActivityOpening } from "@/lib/activityOpening";
import { StudentWorkspace } from "@/components/workspace/StudentWorkspace";
import type { SolutionElementDef } from "@/components/workspace/SolutionElementMount";
import type { DocumentElementDef } from "@/components/workspace/DocumentElementMount";
import type { ConceptMapElementDef } from "@/components/workspace/ConceptMapView";
import type { ConceptNodeStatus } from "@/components/workspace/ConceptMapGraph";
import { DocumentsPanel, type ActivityMaterial } from "@/components/workspace/DocumentsPanel";
import { createDocumentRequestStore, DocumentRequestProvider } from "@/components/workspace/documentRequest";
import {
  createTutorNotesBridge,
  SaveNotesProvider,
  TutorNotesBridgeProvider,
  useSaveTutorNotes,
} from "@/components/workspace/tutorNotes";
import { reportDocumentEvent } from "@/lib/documentApi";
import { workspaceContentKind } from "./workspaceContent";
import { RATIO_WORKBENCH_FIRST, useResizableWorkspaceRatio } from "@/hooks/useResizableWorkspaceRatio";
import {
  markMobileTabChosen,
  parseStudentView,
  recallStudentView,
  rememberStudentView,
  studentChoseMobileTab,
  type StudentView,
} from "@/lib/studentView";
import {
  LocaleProvider,
  recallActivityLanguage,
  rememberActivityLanguages,
  toLocale,
  useT,
  type Locale,
  type MessageKey,
} from "@/i18n";

// Sandbox origin for the sim artefact iframes. NEXT_PUBLIC_MCP_SANDBOX_URL
// points at /sandbox.html on the sandbox service; strip the suffix so we
// have the bare origin, then GenericArtefactFrame (inside StudentWorkspace)
// appends the artefact path.
// Empty string => sim launcher disabled (graceful — workspace still works).
const BOLDKAST_SANDBOX_ORIGIN = (process.env.NEXT_PUBLIC_MCP_SANDBOX_URL ?? "")
  .replace(/\/sandbox\.html$/, "");


/**
 * MULTI-SURFACE-A2UI M3 — chat page surface mounts.
 *
 * The chat page wraps in <SurfaceRegistryProvider> and declares mounts for
 * the four named A2UI surfaces. Each mount is conditional on having content
 * — empty surfaces don't add visible DOM. Layout intent:
 *   - workspace : displaces or sits alongside the DocumentPanel (w-1/2 region)
 *   - sidebar   : appends to the bottom of the existing aside
 *   - modal     : fixed-position overlay at page root (M4 wires the
 *                 user-gesture guard; M3 just shows it when populated)
 */
function WorkspaceSurfaceRegion({ sessionId }: { sessionId: string | null }) {
  const state = useSurfaceState("workspace");
  if (!state?.surface) return null;
  // Workspace is a flex sibling of the chat panel. Each gets `flex-1
  // min-w-0` so they share the parent row proportionally and BOTH can
  // shrink below their natural content size when the viewport is narrow.
  // `max-w-xl` caps the workspace so it doesn't dominate on wide screens;
  // the chat is the primary interaction surface and shouldn't be squeezed
  // by small dashboard content. Cap is generous (576px) — forks with
  // larger dashboards override via SurfaceRegistry policy.
  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-hidden border-r md:max-w-xl">
      <div className="min-h-0 flex-1 overflow-auto p-3">
        <A2UISurfaceMount
          surfaceId="workspace"
          className="h-full"
          sessionId={sessionId}
        />
      </div>
    </div>
  );
}

function SidebarSurfaceRegion({ sessionId }: { sessionId: string | null }) {
  const state = useSurfaceState("sidebar");
  if (!state?.surface) return null;
  return (
    <div className="border-t px-2 py-2">
      <A2UISurfaceMount surfaceId="sidebar" sessionId={sessionId} />
    </div>
  );
}

function ModalSurfaceRegion({ sessionId }: { sessionId: string | null }) {
  const state = useSurfaceState("modal");
  if (!state?.surface) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6">
      <div className="max-w-xl rounded-lg border bg-background p-4 shadow-xl">
        <A2UISurfaceMount surfaceId="modal" sessionId={sessionId} />
      </div>
    </div>
  );
}

/**
 * MULTI-SURFACE-A2UI M4 — wires the session-id transition to surface
 * lifecycle policy. When the user starts/switches sessions, session-scoped
 * surfaces (workspace, sidebar by default) clear automatically. The hook
 * is idempotent on the same sessionId so it won't fire on render.
 */
function SurfaceSessionLifecycle({ sessionId }: { sessionId: string | null }) {
  useClearSurfacesOnSessionChange(sessionId);
  return null;
}

function GroupSessionEnded({ groupCode }: { groupCode: string | null }) {
  const t = useT("ChatPage");
  const preview = (groupCode ?? "").startsWith(PREVIEW_CODE_PREFIX);
  return (
    <div
      role="alert"
      data-testid="group-session-ended"
      className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center text-sm"
    >
      <p className="text-base font-semibold">{t("sessionEndedTitle")}</p>
      <p className="max-w-md text-muted-foreground">{preview ? t("previewEndedBody") : t("sessionEndedBody")}</p>
      {preview ? null : (
        <Link className="underline" href="/group">
          {t("joinAgain")}
        </Link>
      )}
    </div>
  );
}

export default function ChatPage({
  params,
}: {
  params: Promise<{ path: string[] }>;
}) {
  const { path } = use(params);
  const { user, loading } = useAuth();
  const router = useRouter();
  // Wait for auth to hydrate AND the user to be signed in before firing the
  // by-slug fetch. Without `user` in the gate, an unauth visitor would fire
  // a tokenless request, get 401, and see "Skill not found" before the
  // redirect to / kicks in.
  const { skillId, loading: resolving, notFound } = useSlugResolution(path, !loading && !!user);
  // No activity has been resolved yet: the person's own language (the root
  // provider — their DA | EN choice, else the site default).
  const t = useT("ChatPage");

  useEffect(() => {
    if (!loading && !user) router.replace("/");
  }, [loading, user, router]);

  // The group's code was revoked or ran out while the page was open. Say so,
  // and unmount the workspace, rather than leave a page whose calls now carry
  // no token (see markGroupSessionEnded).
  const group = useOptionalAnonymousGroupAuth();
  if (group?.status === "expired") {
    return <GroupSessionEnded groupCode={group.groupCode ?? readEndedGroupSession()?.group_code ?? null} />;
  }

  if (loading || resolving) {
    return <div className="p-6 text-sm text-muted-foreground">{t("loading")}</div>;
  }
  if (!user) return null;
  if (notFound || !skillId) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-sm text-muted-foreground">
        <p>{t("notFound")}</p>
        <Link className="underline" href="/">{t("backHome")}</Link>
      </div>
    );
  }

  // path is validated by useSlugResolution. Friendly URL is 2 segments
  // (@owner/slug); a raw skill id is 1 segment (/chat/{skillId}). Build the
  // matching prefix for session-URL navigation either way.
  const pathPrefix = path.length >= 2 ? `/chat/${path[0]}/${path[1]}` : `/chat/${path[0]}`;

  return (
    <ProactiveSimProvider>
      <ChatPageInner skillId={skillId} pathPrefix={pathPrefix} user={user} />
    </ProactiveSimProvider>
  );
}

function ChatPageInner({
  skillId,
  pathPrefix,
  user,
}: {
  skillId: string;
  pathPrefix: string;
  user: User;
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlSessionId = searchParams.get("session");
  // ALS-1: the activity this chat runs. A group runs many activities, each its
  // own conversation; a legacy lesson (no act- id) falls back to its skill id.
  const activityId = searchParams.get("activity_id") || skillId;
  const t = useT("ChatPage");

  // 1.1.145 D2 / M1 — for an anonymous-group student the SERVER decides the
  // session: POST /api/auth/group/session returns the (group, activity)'s active
  // session or creates it in a transaction, and the chat waits for it before
  // building the agent. This replaces three client paths that raced each other —
  // a minted UUID bootstrapped at once (first-wins pointer), the join-time
  // group-level resumedSessionId fast path, and a GET /active-session adoption —
  // which left any device that lost a simultaneous open on a private session no
  // groupmate watched, and moved it onto the winner's on reload (V2).
  // Teachers (Firebase) keep their own session list and the URL-driven path.
  const isGroup = useMemo(() => isAnonymousGroupAuthMode(), []);
  const {
    session: groupSession,
    failed: groupSessionFailed,
    retry: retryGroupSession,
  } = useGroupSession(isGroup, skillId, activityId, user.uid);

  // The URL follows the server's choice (a reload, a copied link or the resume
  // banner all read it), never the other way round: a stale ?session= — a
  // teacher reset, another activity's link — is replaced, not adopted.
  useEffect(() => {
    if (!groupSession || typeof window === "undefined") return;
    const live = new URLSearchParams(window.location.search);
    if (live.get("session") === groupSession.sessionId) return;
    live.set("session", groupSession.sessionId);
    router.replace(`${pathPrefix}?${live.toString()}`);
  }, [groupSession, pathPrefix, router]);

  if (isGroup && !groupSession) {
    return groupSessionFailed ? (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-sm text-muted-foreground">
        <p>{t("sessionFailed")}</p>
        <button
          type="button"
          onClick={retryGroupSession}
          className="rounded border px-3 py-1 text-foreground hover:bg-muted"
        >
          {t("tryAgain")}
        </button>
      </div>
    ) : (
      <div className="p-6 text-sm text-muted-foreground">{t("sessionResolving")}</div>
    );
  }

  return (
    <ChatThread
      skillId={skillId}
      pathPrefix={pathPrefix}
      user={user}
      urlSessionId={urlSessionId}
      groupSessionId={groupSession?.sessionId ?? null}
      groupSessionCreated={groupSession?.created ?? false}
    />
  );
}

function ChatThread({
  skillId,
  pathPrefix,
  user,
  urlSessionId,
  groupSessionId,
  groupSessionCreated,
}: {
  skillId: string;
  pathPrefix: string;
  user: User;
  urlSessionId: string | null;
  /** The server-decided shared session (anonymous-group students), else null. */
  groupSessionId: string | null;
  groupSessionCreated: boolean;
}) {
  // An existing group session is a resume: its workbench state is restored and
  // the resume banner may show. A session this call just created is fresh.
  const resumedSessionId = groupSessionId && !groupSessionCreated ? groupSessionId : null;

  // chat-history-deep-fixes-2 Bug A': pre-allocate a stable threadId so the
  // URL-writeback effect after the first turn doesn't change AGUIProvider's
  // sessionId prop. Without this, useMemo([sessionId, …]) rebuilds the
  // HttpAgent the moment ?session= is written, agent.messages is destroyed,
  // and the user sees turn 1 vanish until the GET refills initialMessages.
  // 1.1.145 M1: for a group student the server's id is the thread id, full stop.
  const stableThreadId = useStableThreadId(urlSessionId, {
    serverSessionId: groupSessionId ?? undefined,
  });

  return (
    <AGUIProvider skillId={skillId} sessionId={stableThreadId}>
      {/* HumanToolEventsProvider MUST wrap ChatShell from outside, not
       *  live inside its return — the workspace artefact surface
       *  (StudentWorkspace → GenericArtefactFrame) calls useHumanToolEvents
       *  during render. If the provider sits inside ChatShell's JSX, those
       *  hook calls fall outside the provider's subtree and silently get the
       *  no-op fallback — POSTs still go out, but no "Sendte spørgsmål med …"
       *  cards render in chat. messages.length is synced via
       *  useSyncMessageCount inside ChatShell. (Was lost between
       *  86e24ee → 3563af1; restored 2026-06-01.) */}
      <HumanToolEventsProvider>
        <ChatShell
          skillId={skillId}
          pathPrefix={pathPrefix}
          user={user}
          stableThreadId={stableThreadId}
          resumedSessionId={resumedSessionId}
          groupShared={groupSessionId !== null}
          groupSessionCreated={groupSessionCreated}
        />
      </HumanToolEventsProvider>
    </AGUIProvider>
  );
}

function StreamErrorBanner({
  error,
  onRetry,
  onDismiss,
}: {
  error: StreamError;
  onRetry: () => void;
  onDismiss: () => void;
}) {
  const t = useT("ChatPage");
  // The budget branch carries the backend's own sentence; every other kind is
  // one of ours, translated by code.
  const text = error.code === "budget" ? error.message : t(`error_${error.code}`);
  return (
    <div className="inline-block max-w-[80%] space-y-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
      <p>{text}</p>
      <div className="flex gap-2">
        {error.retryable && (
          <button
            type="button"
            onClick={onRetry}
            className="rounded border border-destructive/40 px-2 py-0.5 text-xs hover:bg-destructive/20"
          >
            {t("tryAgain")}
          </button>
        )}
        <button
          type="button"
          onClick={onDismiss}
          className="rounded border border-destructive/20 px-2 py-0.5 text-xs text-destructive/70 hover:bg-destructive/10"
        >
          {t("dismiss")}
        </button>
      </div>
    </div>
  );
}

// Stable empty array for the no-restore branch of useSeedRestoredInteractions
// — a fresh `[]` each render would re-fire the seed effect every render.
const NO_RESTORED_INTERACTIONS: HumanToolEvent[] = [];

function ChatShell({
  skillId,
  pathPrefix,
  user,
  stableThreadId,
  resumedSessionId,
  groupShared,
  groupSessionCreated,
}: {
  skillId: string;
  pathPrefix: string;
  user: User;
  stableThreadId: string;
  resumedSessionId: string | null;
  /** 1.1.145 — this chat is a group's shared, server-decided session. */
  groupShared: boolean;
  /** The server minted the session on this open (fresh: greet, no restore). */
  groupSessionCreated: boolean;
}) {
  // ALS-1 M0: the chat runs a SKILL but is scoped to a specific ACTIVITY. The
  // lesson card opens /chat/{skillId}?activity_id={act-…}; the activity selects the
  // teacher-focus + workbench config. Falls back to skillId for teacher chats /
  // direct skill links (the backend's legacy welding), so nothing else changes.
  const _chatSearchParams = useSearchParams();
  const activityId = _chatSearchParams.get("activity_id") || skillId;
  // Progress + workbench persistence are ACTIVITY-store-only: the table, writing,
  // concept and checklist progress routes read/write the activities store and
  // 404 (teacher) or write unreachable rows (student) for any id that is not an
  // activity. A bare /chat/{skillId} link has no activity — a teacher's open tab
  // on one produced exactly that on prod (2026-09-14/15: GET /activities/{skillId}/
  // table 404 loops, PUT 403 "recorded per student group"). So progress calls get
  // the act--scoped id or nothing — the workbench elements are all designed to
  // degrade to local state when it is undefined (WorkbenchTable's "pre-1.1.88
  // behaviour", ProgressChecklist's localStorage mode). activity-configs stays on
  // the full activityId — that endpoint dual-reads legacy skill ids on purpose.
  // Same idiom as pulseActivityId below.
  const progressActivityId = activityId.startsWith("act-") ? activityId : undefined;
  // The student's explicit DA | EN choice (2026-09-30). Outranks the activity's
  // language for this screen, the tutor and the read-aloud voice; null when they
  // never chose, which leaves the teacher's language in force.
  const studentLanguage = useStudentLanguage();
  const { setLocale: setUserLocale } = useUserLocale();
  const {
    sessionId: agentSessionId,
    messages,
    toolCalls,
    thinkingContent,
    isThinking,
    stageLabel,
    stage,
    sendMessage,
    isLoading,
    tidyingUp,
    compactions,
    error,
    clearError,
    stop,
    stall,
    retryStalled,
    turnRefused,
    clearTurnRefused,
  } = useSkillAgent({ activityId, language: studentLanguage });
  const {
    displayName,
    mcpServerIds,
    initialMessage: skillInitialMessage,
    slug: skillSlug,
    proactiveGreet: skillProactiveGreet,
    multimodalInput: skillMultimodalInput,
  } = useSkillMeta(skillId);

  const { skills: userSkills, isLoading: skillsLoading } = useUserSkills(user.uid);
  // Anonymous-group users (students joining via teacher-minted codes —
  // ADR-001) don't browse/upload documents in v0.1. Hide the entire
  // doc-browsing surface: tab bar, sidebar doc list, upload zone,
  // document preview panel, document-history panel. Other auth modes
  // see the full inherited template UX. v1 may add a per-skill
  // allowDocumentUpload flag — for v0.1 the auth-mode gate is
  // sufficient since anon-group users only see one skill anyway.
  const showDocumentUI = !isAnonymousGroupAuthMode();
  // PEDCTX M2 — the AIPLA workspace pane mounts only for the v0.1 demo
  // skill (problem-set-hints) in anon-group mode. Non-anon users get
  // the inherited template surface (DocTabs + DocumentPanel). Once v1
  // ships more student-facing skills the gate widens; for now the
  // workspace is purpose-built for the one demo flow.
  // TAA-1 M1: teacher-authored checklist for THIS activity, resolved via the
  // student's group→class binding (M1.2 endpoint). Composed into the workspace
  // generically — for sims it sits alongside the sim handles its own;
  // for no-sim concept activities it IS the workspace.
  const [activeChecklist, setActiveChecklist] = useState<ChecklistItem[]>([]);
  // 1.1.38 M1 — the activity's teacher-defined data tables (student-fillable),
  // rendered in the workspace column via the element registry.
  const [activeTable, setActiveTable] = useState<TableElementDef[]>([]);
  // 1.1.38 M2 — charts that plot the activity's data table.
  const [activeChart, setActiveChart] = useState<ChartElementDef[]>([]);
  // 1.1.38 M3 — formula calculators (computed client-side via the safe parser).
  const [activeCalculator, setActiveCalculator] = useState<CalculatorElementDef[]>([]);
  // 1.1.38 M4 — teacher-authored instructions / reference notes (Markdown).
  const [activeNote, setActiveNote] = useState<NoteElementDef[]>([]);
  // 1.1.73 — the student's own writing surfaces (prose they keep + export).
  const [activeWriting, setActiveWriting] = useState<WritingElementDef[]>([]);
  // The activity's title, stamped into a downloaded writing export so a file
  // that reaches a teacher says which lesson it came from.
  const [activeTitle, setActiveTitle] = useState<string>("");
  const [resolvedOpening, setResolvedOpening] = useState<{
    activityId: string;
    title: string;
    opening: ActivityOpening | null;
  } | null>(null);
  const currentOpening = resolvedOpening?.activityId === activityId ? resolvedOpening : null;
  // 1.1.108 M1 — the activity's language, from the same config field the tutor's
  // language directive reads. null until the config arrives (or when this chat
  // has no activity), in which case the skill's voice language decides below.
  // Seeded from what the lesson picker already knew, so an English activity
  // does not paint Danish while its config is in flight.
  const [activeLanguage, setActiveLanguage] = useState<Locale | null>(() => recallActivityLanguage(activityId));
  // 2026-11-09 — the teacher-chosen layout for this activity (lib/studentView).
  // Painted from this tab's memory first so a reload does not jump layouts.
  const [studentView, setStudentView] = useState<StudentView>(() => recallStudentView(activityId));
  // 1.1.45 M4 — the rich-text solution editor element (JB-2 "din løsning").
  const [activeSolution, setActiveSolution] = useState<SolutionElementDef[]>([]);
  // 1.1.41 M1 — the vetted sim artefact this activity hosts (resolved from the
  // catalogue), mounted as the workspace surface via the generic frame.
  const [activeArtefact, setActiveArtefact] = useState<ActivityArtefact | null>(null);
  // 1.1.33 M2b/M1 — the activity's grounding documents (names-always + a
  // studentVisible flag), surfaced in the Documents workbench panel.
  const [activeMaterials, setActiveMaterials] = useState<ActivityMaterial[]>([]);
  // 1.1.48 — the document-upload element (JB-1 "din fil"); reconciled from the
  // legacy workbench_type="document" mode into a composable element.
  const [activeDocument, setActiveDocument] = useState<DocumentElementDef[]>([]);
  // Living concept map (CONCEPT-1 M1) — read-only orientation; M3 lights the
  // nodes up from the checkpoint state.
  const [activeConceptMap, setActiveConceptMap] = useState<ConceptMapElementDef[]>([]);
  // CONCEPT-1 M3 — this group's checkpoint states (node id → status). Polled
  // at turn end via the API (NOT onSnapshot — group JWTs aren't Firebase
  // identities, so client-SDK listeners are denied).
  const [conceptNodeStates, setConceptNodeStates] = useState<Record<string, ConceptNodeStatus>>({});
  // 1.1.62 M3 — per-group checklist (ILO) tick state. Refetched at turn end
  // like the concept map above, so a step the TUTOR just marked appears
  // without a reload.
  const [checklistItemStates, setChecklistItemStates] = useState<Record<string, ChecklistItemState>>({});
  // Persona (1.1.12) resolved for this activity — the bot bubbles show its
  // avatar + name. Optional; null leaves the default brand byline.
  const [activePersona, setActivePersona] = useState<PersonaSummary | null>(null);
  // Config-driven workspace gate: any workspace surface present (a vetted
  // artefact or an authored element) → render the column. USR-1: purely
  // content-driven — no skill-slug sim registry.
  const workspaceKind = workspaceContentKind(
    activeChecklist.length > 0 ||
      activeTable.length > 0 ||
      activeChart.length > 0 ||
      activeCalculator.length > 0 ||
      activeNote.length > 0 ||
      activeWriting.length > 0 ||
      activeSolution.length > 0 ||
      activeDocument.length > 0 ||
      activeConceptMap.length > 0 ||
      activeArtefact != null,
  );
  // 1.1.33 M1 — the student's uploaded photos this session (native AG-UI image
  // parts already on the messages); fed to the Documents panel's gallery.
  const uploadedImages = messages.flatMap((m) => m.images ?? []);
  // Documents (assigned materials OR uploads) also warrant the workspace column,
  // even for a bare concept activity with no sim/checklist.
  const hasDocuments = activeMaterials.length > 0 || uploadedImages.length > 0;
  const showWorkspace =
    isAnonymousGroupAuthMode() && (workspaceKind !== "none" || hasDocuments);
  // The generic-artefact activity surface (sim + elements + documents) is the
  // shared StudentWorkspace — the same component the builder preview renders,
  // and it owns its own documents panel. USR-1: this is now the ONLY workspace
  // render path, so any non-empty workspace uses it; the standalone
  // DocumentsPanel below only serves chat-only activities (workspaceKind ===
  // "none" but with assigned materials / uploads).
  const usesStudentWorkspace = workspaceKind !== "none";

  // Fetch this activity's teacher-authored checklist (M1.2 resolves it from the
  // student's class). Optional — failure/absence leaves the chat-only render.
  useEffect(() => {
    if (!skillId || !isAnonymousGroupAuthMode()) {
      setResolvedOpening(null);
      setActiveChecklist([]);
      setActiveTable([]);
      setActiveChart([]);
      setActiveCalculator([]);
      setActiveNote([]);
      setActiveWriting([]);
      setActiveTitle("");
      setActiveSolution([]);
      setActiveDocument([]);
      setActiveConceptMap([]);
      setActiveArtefact(null);
      setActivePersona(null);
      setActiveMaterials([]);
      setActiveLanguage(recallActivityLanguage(activityId));
      setStudentView("chat");
      return;
    }
    let alive = true;
    // Switching activity: paint in the new one's remembered language, not the
    // previous activity's, while its config is in flight.
    setActiveLanguage(recallActivityLanguage(activityId));
    setStudentView(recallStudentView(activityId));
    // ALS-1 M0: resolve the workbench config (checklist/tables/persona/materials)
    // by ACTIVITY id, not skill id — so two concept activities in one class show
    // their own elements. The /active endpoint is dual-read (act- → new store,
    // else legacy composite), so this works pre- and post-migration.
    fetchWithAuth(`/api/proxy/api/activity-configs/active/${encodeURIComponent(activityId)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!alive || !data) return;
        setResolvedOpening({ activityId, title: data.title ?? "", opening: data.opening ?? null });
        if (Array.isArray(data.checklist)) setActiveChecklist(data.checklist as ChecklistItem[]);
        if (Array.isArray(data.table)) setActiveTable(data.table as TableElementDef[]);
        if (Array.isArray(data.chart)) setActiveChart(data.chart as ChartElementDef[]);
        if (Array.isArray(data.calculator)) setActiveCalculator(data.calculator as CalculatorElementDef[]);
        if (Array.isArray(data.note)) setActiveNote(data.note as NoteElementDef[]);
        if (Array.isArray(data.writing)) setActiveWriting(data.writing as WritingElementDef[]);
        if (typeof data.title === "string") setActiveTitle(data.title);
        const language = toLocale(typeof data.language === "string" ? data.language : null);
        setActiveLanguage(language);
        if (activityId) rememberActivityLanguages([[activityId, language]]);
        if (Array.isArray(data.solution)) setActiveSolution(data.solution as SolutionElementDef[]);
        if (Array.isArray(data.document)) setActiveDocument(data.document as DocumentElementDef[]);
        if (Array.isArray(data.conceptMap)) setActiveConceptMap(data.conceptMap as ConceptMapElementDef[]);
        setActiveArtefact((data.artefact as ActivityArtefact | null) ?? null);
        setActivePersona((data.persona as PersonaSummary | null) ?? null);
        setActiveMaterials(Array.isArray(data.materials) ? (data.materials as ActivityMaterial[]) : []);
        const view = parseStudentView(data.studentView);
        setStudentView(view);
        rememberStudentView(activityId, view);
      })
      .catch(() => {
        /* checklist + persona are optional — stay chat-only on failure */
      });
    return () => {
      alive = false;
    };
  }, [skillId, activityId]);

  // CONCEPT-1 M3 — light the map up: fetch this group's checkpoint states when
  // the activity has a map, and refetch at every turn end (`isLoading` falls)
  // so a just-recorded checkpoint shows without a reload.
  useEffect(() => {
    if (isLoading || activeConceptMap.length === 0 || !isAnonymousGroupAuthMode()) return;
    if (!progressActivityId) return; // no activity → no progress store to read
    let alive = true;
    fetchWithAuth(`/api/proxy/api/activities/${encodeURIComponent(progressActivityId)}/concept-progress`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!alive || !data?.nodeStates) return;
        const states: Record<string, ConceptNodeStatus> = {};
        for (const [nid, s] of Object.entries(data.nodeStates as Record<string, { status?: string }>)) {
          if (s?.status === "partial" || s?.status === "demonstrated") states[nid] = s.status;
        }
        setConceptNodeStates(states);
      })
      .catch(() => {
        /* light-up is progressive enhancement — the map still renders */
      });
    return () => {
      alive = false;
    };
  }, [isLoading, activeConceptMap.length, progressActivityId]);

  // 1.1.62 M3 — checklist tick state for THIS group. Same shape as the concept
  // light-up above: fetch when the activity has a checklist, refetch at every
  // turn end so an AI tick lands without a reload. Group-token read
  // (fetchWithAuth), gated on anonymous-group mode — a teacher preview has no
  // group and correctly falls back to the component's local state.
  useEffect(() => {
    if (isLoading || activeChecklist.length === 0 || !isAnonymousGroupAuthMode()) return;
    if (!progressActivityId) return; // no activity → no progress store to read
    let alive = true;
    fetchWithAuth(`/api/proxy/api/activities/${encodeURIComponent(progressActivityId)}/checklist-progress`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!alive || !data?.itemStates) return;
        setChecklistItemStates(data.itemStates as Record<string, ChecklistItemState>);
      })
      .catch(() => {
        /* progressive enhancement — the checklist still renders and still ticks */
      });
    return () => {
      alive = false;
    };
  }, [isLoading, activeChecklist.length, progressActivityId]);
  const searchParams = useSearchParams();
  const router = useRouter();
  const [draft, setDraft] = useState("");
  // 1.1.118 — physics symbol strip. The input ref exists so a chip can insert
  // at the caret rather than the end; the strip winks open once per device.
  const composerInputRef = useRef<HTMLInputElement | null>(null);
  const symbolStrip = useSymbolStrip({ wink: true });
  const insertSymbol = useCallback(
    (glyph: string) => {
      const el = composerInputRef.current;
      const r = insertAtCaret(draft, glyph, el?.selectionStart, el?.selectionEnd);
      setDraft(r.value);
      restoreCaret(el, r.caret);
    },
    [draft],
  );
  // 1.1.7 multimodal upload — staged images for the next turn (gated by the
  // skill's multimodalInput flag at render time). Owns guardrail + resize +
  // object-URL cleanup; handleSend reads `.attachments` and calls `.clear()`.
  const images = useImageAttachments();
  // VOICE-IN-REC M3 — composer mic (talk-to-type XOR record-lesson). Gated on
  // the class capability flags from voice config; dictation fills the draft.
  const composerVoice = useVoiceConfig(skillId, undefined, studentLanguage);
  // The student UI speaks the activity's language (1.1.108 M1) — unless the
  // student chose one with the switch in the top bar, which wins (2026-09-30).
  // A chat with no activity falls back to the skill/class voice language, then
  // to Danish — never to the browser's.
  const locale: Locale = studentLanguage ?? activeLanguage ?? toLocale(composerVoice.tts.language);
  const t = useT("ChatPage", locale);
  const tStage = useT("StageProgress", locale);
  // The typing indicator's stage, in the activity's language when the backend
  // sent a key this client knows; its English label otherwise (1.1.108).
  const stageText =
    stage?.key && ["thinking", "callingTool", "readingDocuments"].includes(stage.key)
      ? tStage(stage.key as MessageKey<"StageProgress">, stage.params)
      : stageLabel;
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  // Only one getUserMedia stream is ever live. While a lesson records, talk-to-
  // type taps the recording's audio (it used to be disabled — a group that was
  // recording could not dictate, 2026-11-23 feedback). While dictation holds
  // its own mic, Record waits for it to finish.
  const [lessonRecorder, setLessonRecorder] = useState<SegmentedRecorder | null>(null);
  const [dictationOwnMic, setDictationOwnMic] = useState(false);
  // resize-workspace sprint — chat <-> workspace split ratio.
  // Keyed by skillSlug so KineBot remembers a different width than
  // LED Planck (per-skill defaults in the hook).
  // The work-first view keeps its own remembered split (a split dragged in
  // today's layout means the opposite thing with the panes swapped).
  const workFirst = studentView === "workbench";
  const photoView = studentView === "photo";
  const { ratio: workspaceRatio, setRatio: setWorkspaceRatio } = useResizableWorkspaceRatio(
    workFirst ? `${skillSlug ?? ""}:workbench` : (skillSlug ?? ""),
    workFirst ? RATIO_WORKBENCH_FIRST : undefined,
  );
  // The photo view switches the camera on for any tutor (the backend gives the
  // tutor the image guidance to match — adk.multimodal.activity_takes_photos).
  const imagesAllowed = skillMultimodalInput || photoView;
  const workspaceFullscreen = workspaceRatio === 1;
  // Mobile-only tab state. On md+ both chat and workspace render
  // side-by-side and this state is ignored. Below md ("one shared
  // phone per three students" — Jutland-brief target form-factor),
  // a 50/50 split would cram the Boldkast sim to ~180px wide. Tab
  // pattern instead: one panel visible at a time, swap with the
  // header tab bar. Default "chat" because the welcome panel +
  // input bar are the natural first focus. Persists per skill so
  // a refresh keeps the student's place.
  const [mobileTab, setMobileTab] = useState<"chat" | "workspace">("chat");
  useEffect(() => {
    if (typeof window === "undefined") return;
    const stored = window.sessionStorage.getItem(`aipla.mobileTab:${skillId}`);
    if (stored === "workspace") setMobileTab("workspace");
  }, [skillId]);
  useEffect(() => {
    if (typeof window === "undefined") return;
    window.sessionStorage.setItem(`aipla.mobileTab:${skillId}`, mobileTab);
  }, [skillId, mobileTab]);
  // Work-first view: on a phone the work tab opens first — unless the student
  // has picked a tab themselves in this tab session.
  useEffect(() => {
    if (workFirst && !studentChoseMobileTab(skillId)) setMobileTab("workspace");
  }, [workFirst, skillId]);
  const chooseMobileTab = useCallback(
    (tab: "chat" | "workspace") => {
      markMobileTabChosen(skillId);
      setMobileTab(tab);
    },
    [skillId],
  );
  // 1.1.147 M3b — a document the tutor names in the chat opens in the
  // workspace's reader (and brings the workspace tab forward on a phone).
  const [docRequests] = useState(createDocumentRequestStore);
  const openNamedDocument = useCallback(
    (docId: string) => {
      docRequests.request(docId);
      setMobileTab("workspace");
    },
    [docRequests],
  );
  // Bootstrap the ChatSessionIndex doc as soon as we have a session id —
  // closes the 2026-05-21 iframe-context 404 race where workspace POSTs
  // fire before the first chat turn creates the index via
  // make_session_tracker.before_agent_callback. Fire-and-forget: errors
  // are non-fatal because the agent-side callback still runs as a
  // backstop on first turn.
  const bootstrappedSessionsRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!agentSessionId) return;
    if (bootstrappedSessionsRef.current.has(agentSessionId)) return;
    bootstrappedSessionsRef.current.add(agentSessionId);
    void fetchWithAuth(`/api/proxy/api/sessions/${agentSessionId}/bootstrap`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // ALS-1: scope the group's active-session mapping per activity, so each
      // activity keeps its own conversation instead of sharing the group's.
      body: JSON.stringify({ skillId, activityId }),
    }).catch((err) => {
      if (process.env.NODE_ENV !== "production") {
        // eslint-disable-next-line no-console
        console.warn("[session_bootstrap] failed:", err);
      }
    });
  }, [agentSessionId, skillId, activityId]);

  // 1.F: fetch workbench state from the prior session so artefacts can
  // be restored via aipla:restore (M6). Also controls the banner.
  const [restoredWorkbenchState, setRestoredWorkbenchState] = useState<
    Record<string, unknown>
  >({});
  const [showResumeBanner, setShowResumeBanner] = useState(false);
  const restoreFetchedRef = useRef(false);
  useEffect(() => {
    if (!resumedSessionId) return;
    if (restoreFetchedRef.current) return;
    restoreFetchedRef.current = true;
    fetchWithAuth(`/api/proxy/api/sessions/${resumedSessionId}/restore`, {
      method: "POST",
    })
      .then((r) => r.json())
      .then(
        (data: {
          workbenchState: Record<string, unknown>;
          messages: unknown[];
        }) => {
          if (
            data.workbenchState &&
            Object.keys(data.workbenchState).length > 0
          ) {
            setRestoredWorkbenchState(data.workbenchState);
          }
          if (data.messages && data.messages.length > 0) {
            setShowResumeBanner(true);
          }
        },
      )
      .catch(() => {
        // Non-fatal — student gets a fresh-looking chat; restore is best-effort
      });
  }, [resumedSessionId]);

  const [showDocBrowser, setShowDocBrowser] = useState(true);
  const [showUpload, setShowUpload] = useState(false);
  const [openTabs, setOpenTabs] = useState<DocTabData[]>([]);
  const [activeTabId, setActiveTabId] = useState<string | null>(null);
  const lastUserMessageRef = useRef<string>("");
  // Flush hook registered by the mounted sim artefact (StudentWorkspace →
  // GenericArtefactFrame). Awaited before each outgoing message so an artefact
  // that buffers continuous input (Boldkast's commit-on-submit sliders) commits
  // its latest state to the tutor BEFORE the turn reads it. null when no sim is
  // open. Resolves on commit, or a short cap when nothing was pending.
  const artefactFlushRef = useRef<(() => Promise<void>) | null>(null);

  // Session routing: read ?session= from URL, allow programmatic navigation.
  // 1.1.145 M1: a group student's session is the server-decided thread id from
  // the first render — not the URL, which only catches up a tick later.
  const urlSession = searchParams.get("session");
  const sessionId = groupShared ? stableThreadId : urlSession;

  // 1.1.151 F6 — "Gem som noter" on a tutor reply: the STUDENT appends it to
  // their own writing surface (or copies it when the activity has none). The
  // mounted writing element registers on the bridge; ChatMessageList's bubbles
  // read the action from context. Offered in activity chats only.
  const [notesBridge] = useState(createTutorNotesBridge);
  const saveNotesAction = useSaveTutorNotes({
    bridge: notesBridge,
    writing: activeWriting,
    activityId: progressActivityId,
    sessionId: sessionId ?? agentSessionId,
  });

  // 1.1.53 M1 — live pulse for the group's shared session. Since 1.1.145 M3 it
  // is keyed by the activity, or by the skill for a legacy lesson — the same
  // scope the backend's turn-lock and revision use (`group_sessions.scope_key`),
  // so two legacy lessons on one code no longer share a lock or a counter.
  const {
    revision: groupRevision,
    turnInFlight: groupTurnInFlightRaw,
    activeDevices: groupActiveDevices,
  } = useGroupPulse(activityId);
  // 1.1.145 M2 — EVERY device keeps syncing, not only one that has never sent:
  // ChatMessageList's shared mode folds this device's live messages into the
  // refetched transcript, so the 1.1.53 "pure watcher" gate (and the ghost
  // context it left behind the moment a student spoke) is gone. The revision is
  // held while this device's own turn streams — a refetch mid-turn would read a
  // half-persisted turn — and released when it ends, which fetches it whole.
  const heldRevisionRef = useRef(0);
  if (!isLoading) heldRevisionRef.current = groupRevision;
  const syncRevision = groupShared ? heldRevisionRef.current : 0;
  const {
    initialMessages,
    initialInteractions,
    interactionsTruncated,
    historyError,
    sessionGone,
    syncedFrom,
  } = useSessionMessages(sessionId, syncRevision);
  // Stable identity so the message list's fold memo only recomputes on change.
  const sharedTranscriptOpts = useMemo(() => ({ syncedFrom }), [syncedFrom]);
  // Another group member's turn is streaming (and it isn't THIS device's own
  // send — that's `isLoading`). Drives the composer lock + queue below.
  const groupTurnInFlight = groupTurnInFlightRaw && !isLoading;
  // 1.1.53 M1 — a message the student composed while a groupmate held the turn.
  // Held locally and auto-sent when the shared session frees (soft turn-lock),
  // so two students can't race two parallel turns onto one session.
  const [queuedMessage, setQueuedMessage] = useState<string | null>(null);
  // 1.1.145 — a send the turn-lock refused (409): another device's message
  // reached the tutor first, in the gap before this device's pulse showed it.
  // The text is queued, not lost, and held until that turn has finished (the
  // revision advances) — re-sending at once would only be refused again.
  const [refusedHold, setRefusedHold] = useState<number | null>(null);
  useEffect(() => {
    if (turnRefused === null) return;
    setQueuedMessage(turnRefused);
    setRefusedHold(groupRevision);
    clearTurnRefused();
  }, [turnRefused, clearTurnRefused, groupRevision]);
  useEffect(() => {
    if (refusedHold === null) return;
    if (groupRevision > refusedHold) {
      setRefusedHold(null);
      return;
    }
    // Backstop: a holder that crashed never bumps the revision; its lock
    // expires on the server, so stop waiting for a bump after a while.
    const timer = setTimeout(() => setRefusedHold(null), 20_000);
    return () => clearTimeout(timer);
  }, [refusedHold, groupRevision]);

  // Phase 1.I-PhA proactive greet: fire POST /api/sessions/{id}/greet on
  // chat mount when the skill opts in AND we're starting a brand-new
  // session (no URL ?session= → no historical messages to fetch). The
  // returned text is spliced into `initialMessages` below as a synthetic
  // first assistant message so the student sees the tutor speak first
  // instead of staring at the static welcome banner. Idempotent on the
  // backend; ref-guarded on the frontend.
  // 1.1.145: a group student greets only on the open that CREATED the shared
  // session — the others see that greet arrive through the sync.
  const proactiveGreetEnabled =
    skillProactiveGreet && (groupShared ? groupSessionCreated : sessionId === null);
  const { greetMessage: proactiveGreetMessage, loading: greetLoading } = useProactiveGreet({
    sessionId: stableThreadId,
    skillId,
    enabled: proactiveGreetEnabled,
    activityId,
    language: studentLanguage,
  });
  const { tabs: sessionDocTabs } = useSessionDocuments(sessionId);
  const { sessions, isLoading: sessionsLoading } = useSkillSessions(skillId);

  // Tracks whether the user reached this chat by clicking a conversation
  // thread (resume) vs starting a fresh chat. Backend uses this flag to
  // decide whether to eagerly inline document content into the LLM
  // request (resume → yes, fresh → standard tool-discovery flow).
  // Initial value: ?session= was already in the URL on mount = resume.
  // Updated by handleSelectSession (true) and handleNewSession (false);
  // intentionally NOT set by the URL-writeback effect that runs after a
  // fresh chat's first message — that's not a resume.
  // Whether this mount resumed an existing session — gates rendering of the
  // fetched history (initialMessages). Robust to the anon-group async
  // session-adoption that previously left history unrendered on reload; see
  // useEnteredViaResume for the full rationale. Explicit nav still sets it
  // directly (select-thread → true, new-conversation → false).
  // 1.1.145: a group session created on this open is fresh, not a resume, even
  // though its id is known from the first render.
  const [enteredViaResume, setEnteredViaResume] = useEnteredViaResume(
    groupShared && groupSessionCreated ? null : sessionId,
    messages.length,
  );

  // When the URL points at an existing session and we've resolved its
  // documentIds, mount those tabs (with `included: true`) so the user lands
  // on the same workspace they had during the original conversation. Only
  // fires once per session-load — `lastSyncedSessionId` ref guards against
  // wiping subsequent tab edits the user makes inside the same session.
  const lastSyncedSessionId = useRef<string | null>(null);
  useEffect(() => {
    if (!sessionId) {
      // Cleared back to a fresh chat — drop the ref so revisiting the same
      // session later still hydrates its tabs.
      lastSyncedSessionId.current = null;
      return;
    }
    if (sessionDocTabs === null) return;
    if (lastSyncedSessionId.current === sessionId) return;
    lastSyncedSessionId.current = sessionId;
    setOpenTabs(sessionDocTabs);
    setActiveTabId(sessionDocTabs[0]?.id ?? null);
  }, [sessionId, sessionDocTabs]);

  const navigateToSession = useCallback(
    (sid: string) => {
      const params = new URLSearchParams(searchParams.toString());
      params.set("session", sid);
      router.replace(`${pathPrefix}?${params.toString()}`);
    },
    [router, pathPrefix, searchParams],
  );

  // Pin the URL to the agent's session id once a fresh chat has produced its
  // first user message. Without this the ChatSessionIndex row exists in
  // Firestore but the URL never reflects it, so a refresh starts a new chat
  // and the existing session looks "lost". Skip when the URL already has a
  // session — the resume path is already pointing at the right id.
  useEffect(() => {
    if (!sessionId && agentSessionId && messages.length > 0) {
      navigateToSession(agentSessionId);
    }
  }, [sessionId, agentSessionId, messages.length, navigateToSession]);

  const userInitial = (user.displayName ?? user.email ?? "U").charAt(0).toUpperCase();
  const userDisplayName = user.displayName ?? user.email ?? "You";

  // Documents currently included in agent context. Every open tab defaults to
  // included; users uncheck the box on a tab to exclude it without closing it.
  // Derivation extracted to lib/docContext.ts so the multi-doc contract is
  // unit-testable independently of the chat-page render tree
  // (multi-doc-context-fix.md / 1.22 D2).
  const includedDocIds = computeIncludedDocIds(openTabs);

  // 1.1.45 M3b — the document-feedback workbench's active file. Merged into the
  // docs sent to the tutor so it critiques whatever file the student is viewing.
  const [workbenchDocId, setWorkbenchDocId] = useState<string | null>(null);
  const outgoingDocIds = useMemo(
    () =>
      workbenchDocId && !includedDocIds.includes(workbenchDocId)
        ? [...includedDocIds, workbenchDocId]
        : includedDocIds,
    [includedDocIds, workbenchDocId],
  );
  const handleWorkbenchActiveDoc = useCallback(
    (docId: string | null) => {
      setWorkbenchDocId(docId);
      // Research telemetry only (best-effort) — never a tutor-context write.
      if (docId) reportDocumentEvent(sessionId ?? agentSessionId, { kind: "document.open", docId });
    },
    [sessionId, agentSessionId],
  );

  async function handleSend() {
    const text = draft.trim();
    const attachments = images.attachments;
    // Allow an image-only turn (no text) when something is staged.
    if ((!text && attachments.length === 0) || isLoading || error) return;
    // 1.1.53 M1 — a groupmate holds the turn: queue this text and let the
    // auto-flush effect send it when the lock clears, instead of racing a second
    // parallel run onto the shared session (the backend would 409 anyway). Only
    // text is queued; staged images stay in the composer for a manual send.
    if (groupTurnInFlight && text) {
      setQueuedMessage(text);
      setDraft("");
      return;
    }
    lastUserMessageRef.current = text;
    setDraft("");
    // Non-retention: the staged bytes ride this one turn only. Clear the
    // composer immediately — the backend injects them transiently and never
    // persists, so there's nothing to show back in history.
    images.clear();
    // Ask the open sim artefact to flush any buffered state (e.g. Boldkast's
    // commit-on-submit slider values) BEFORE the message goes out, so the tutor
    // sees what the student has set this turn. Awaited (bounded) so the flushed
    // state commits ahead of the AI run reading it; no-op when no sim is open.
    await artefactFlushRef.current?.();
    // Snap to chat tab on mobile so the student sees the response
    // stream in. No effect on md+ where both panels are visible.
    setMobileTab("chat");
    // "in English" / "på dansk" typed in the chat = pressing the switch, so the
    // request sticks for the screen, the tutor and the voice (2026-09-30).
    const requested = detectLanguageRequest(text);
    const switchTo = requested && requested !== locale ? requested : undefined;
    if (switchTo) setUserLocale(switchTo);
    await sendMessage(text, {
      documentIds: outgoingDocIds,
      resumedSession: enteredViaResume,
      attachments: attachments.length > 0 ? attachments : undefined,
      language: switchTo,
    });
  }

  const handleRetry = useCallback(() => {
    const text = lastUserMessageRef.current;
    if (!text) { clearError(); return; }
    clearError();
    void sendMessage(text, {
      documentIds: outgoingDocIds,
      resumedSession: enteredViaResume,
    });
  }, [clearError, sendMessage, outgoingDocIds, enteredViaResume]);

  const handleStarterPrompt = useCallback(async (text: string) => {
    if (isLoading || greetLoading || groupTurnInFlight || error) return;
    lastUserMessageRef.current = text;
    await artefactFlushRef.current?.();
    setMobileTab("chat");
    await sendMessage(text, { documentIds: outgoingDocIds, resumedSession: enteredViaResume });
  }, [isLoading, greetLoading, groupTurnInFlight, error, sendMessage, outgoingDocIds, enteredViaResume]);

  // 1.1.53 M1 — flush a queued message once the group's turn-lock clears (and
  // this device isn't mid-send). Sends exactly once, then clears the queue.
  useEffect(() => {
    if (groupTurnInFlight || isLoading || !queuedMessage || refusedHold !== null) return;
    const text = queuedMessage;
    setQueuedMessage(null);
    lastUserMessageRef.current = text;
    void sendMessage(text, {
      documentIds: outgoingDocIds,
      resumedSession: enteredViaResume,
    });
  }, [groupTurnInFlight, isLoading, queuedMessage, refusedHold, sendMessage, outgoingDocIds, enteredViaResume]);

  const handleAction = useCallback(
    (event: { actionName: string; context: Record<string, unknown> }) => {
      void sendMessage(
        `[a2ui:${event.actionName}] ${JSON.stringify(event.context)}`,
        { documentIds: outgoingDocIds, resumedSession: enteredViaResume },
      );
    },
    [sendMessage, outgoingDocIds, enteredViaResume],
  );

  // MCP App iframe → notification adapter → synthetic chat turn. Goes out as
  // a normal sendMessage (with the same doc-context + resume flags as a typed
  // message). useCallback because it reaches every MessageBubble — an inline
  // arrow here broke their React.memo on every page render.
  const handleIframeChatMessage = useCallback(
    (text: string) => {
      void sendMessage(text, {
        documentIds: outgoingDocIds,
        resumedSession: enteredViaResume,
      });
    },
    [sendMessage, outgoingDocIds, enteredViaResume],
  );

  // Wraps navigateToSession with the resume signal so we differentiate
  // explicit thread clicks from the URL writeback that happens after a
  // fresh chat's first message.
  const handleSelectSession = useCallback(
    (sid: string) => {
      setEnteredViaResume(true);
      navigateToSession(sid);
    },
    [navigateToSession, setEnteredViaResume],
  );

  const handleNewSession = useCallback(() => {
    setEnteredViaResume(false);
    const params = new URLSearchParams(searchParams.toString());
    params.delete("session");
    const qs = params.toString();
    router.replace(qs ? `${pathPrefix}?${qs}` : pathPrefix);
  }, [router, pathPrefix, searchParams, setEnteredViaResume]);

  // Defensive auto-clear: when ANY mutation site reports a deletion via the
  // sessions-changed bus and that id matches the URL session we're showing,
  // navigate to a fresh chat even if the originating handler missed the
  // active-session check (e.g. stale closure props on a detached panel).
  // See docs/design/v6.1.0/implemented/session-delete-ui.md.
  useEffect(() => {
    return subscribeSessionsChangedDetailed((detail) => {
      if (detail.deletedSessionId && detail.deletedSessionId === sessionId) {
        handleNewSession();
      }
    });
  }, [sessionId, handleNewSession]);

  // Stranded-session-prevention (1.23) Option 1: GET /messages returned 404,
  // meaning ?session=X points at a session the backend no longer has. Drop
  // ?session= from the URL so useStableThreadId mints a fresh UUID before
  // the next outbound POST. One-shot — handleNewSession clears sessionId,
  // which resets sessionGone via the hook on the next effect cycle.
  // Not for a group session: the server created its index before the chat
  // mounted, and clearing the URL would only bounce off the server's choice.
  useEffect(() => {
    if (sessionGone && sessionId && !groupShared) {
      handleNewSession();
    }
  }, [sessionGone, sessionId, handleNewSession, groupShared]);

  const handleDeleteSkillSession = useCallback(
    async (sid: string) => {
      // Mirrors DocumentHistoryPanel.handleDelete: confirm + DELETE +
      // dispatch sessions-changed (which both useSkillSessions and any
      // mounted useDocumentSessions listen for, so both panels reconcile)
      // + clear URL if the deleted session is active.
      if (
        !window.confirm(
          "Delete this conversation? This can't be undone from the UI.",
        )
      ) {
        return;
      }
      try {
        const res = await fetchWithAuth(
          `/api/proxy/api/sessions/${encodeURIComponent(sid)}`,
          { method: "DELETE" },
        );
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        notifySessionsChanged({ deletedSessionId: sid });
        if (sid === sessionId) {
          handleNewSession();
        }
      } catch {
        // Backend rejected. Reconcile via the same bus.
        notifySessionsChanged();
      }
    },
    [sessionId, handleNewSession],
  );

  const handleDocClick = useCallback((doc: ParsedDocument) => {
    setOpenTabs((prev) => {
      if (prev.find((t) => t.id === doc.id)) return prev;
      return [
        ...prev,
        { id: doc.id, filename: doc.originalFilename, format: doc.sourceFormat, included: true },
      ];
    });
    setActiveTabId(doc.id);
  }, []);

  const handleTabClose = useCallback((id: string) => {
    setOpenTabs((prev) => {
      const next = prev.filter((t) => t.id !== id);
      if (activeTabId === id) setActiveTabId(next[next.length - 1]?.id ?? null);
      return next;
    });
  }, [activeTabId]);

  const handleTabToggleInclude = useCallback((id: string) => {
    setOpenTabs((prev) =>
      prev.map((t) => (t.id === id ? { ...t, included: !t.included } : t)),
    );
  }, []);

  const inputDisabled = isLoading || error !== null;

  // Esc cancels an in-flight run — perceived-snappiness affordance from
  // ttft-instrumentation.md M2. Bound at document level because the
  // text input is disabled while isLoading (no keydown fires there).
  // No-op when no run is in flight; lets browser handle Esc otherwise.
  useEffect(() => {
    if (!isLoading) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        stop();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [isLoading, stop]);

  // Sync the message count into the surrounding HumanToolEventsProvider
  // (mounted in ChatPageInner) so card dispatches land at the right spot
  // between transcript messages. See provider's comment for why it's
  // upstream of this component.
  useSyncMessageCount(messages.length);

  // 1.1.34 — seed restored MCP-app interaction cards into the provider on a
  // resumed session, so reload re-renders "student did X" before the tutor's
  // reaction (not just the reaction). Gated on enteredViaResume, exactly like
  // initialMessages — a fresh chat seeds nothing (stable empty array).
  // A group session seeds on every refetch (1.1.145 M2): a groupmate's
  // workbench share arrives as a restored card, like their messages do.
  useSeedRestoredInteractions(
    enteredViaResume || groupShared ? initialInteractions : NO_RESTORED_INTERACTIONS,
  );

  // Sprint PROACTIVE-SIM-REACTIVE M8-fix #2 (2026-06-03): populate the
  // ProactiveSimProvider's ref via useEffect AFTER useSkillAgent has
  // produced sendMessage. The provider itself is mounted in ChatPage
  // (the outer component) so the snapshot hooks in THIS component can
  // read context. The ref pattern lets us write the latest wiring on
  // each render without re-rendering the provider.
  const setProactiveSimWiring = useSetProactiveSimWiring();
  // 1.1.154 M1 — never interrupt a student's draft with a proactive turn.
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const onProactiveTrigger = useCallback(
    (trigger: string, attachments?: EncodedImage[]) => {
      if (draftRef.current.trim().length > 0) {
        return;
      }
      void sendMessage(trigger, {
        documentIds: outgoingDocIds,
        resumedSession: enteredViaResume,
        attachments: attachments && attachments.length > 0 ? attachments : undefined,
      });
    },
    [sendMessage, outgoingDocIds, enteredViaResume],
  );
  useEffect(() => {
    setProactiveSimWiring({ skillId, onProactiveTrigger });
    return () => setProactiveSimWiring(null);
  }, [setProactiveSimWiring, skillId, onProactiveTrigger]);

  return (
    <LocaleProvider locale={locale} syncHtmlLang>
    <SurfaceRegistryProvider>
    <SurfaceSessionLifecycle sessionId={sessionId} />
    <main className="flex h-full min-h-0 flex-col">
      <SkillsBar
        skills={userSkills}
        activeSkillId={skillId}
        isLoading={skillsLoading}
        onCreateClick={() => router.push("/skills/new")}
        actions={
          <>
            {/* 1.1.165 — the group's own activity sheet; once the activity resolved. */}
            {isAnonymousGroupAuthMode() && activeTitle.trim() ? (
              <ActivitySheetButton activityId={activityId} />
            ) : null}
            {isAnonymousGroupAuthMode() ? <UiFeedback screen="chat" /> : null}
            <LanguageSwitch value={locale} />
            <AutoReadToggle />
          </>
        }
        groupCode={readStoredGroupSession()?.group_code ?? null}
      />

      {showDocumentUI && (
        <DocTabsBar
          tabs={openTabs}
          activeTabId={activeTabId}
          showBrowser={showDocBrowser}
          onSelect={setActiveTabId}
          onClose={handleTabClose}
          onToggleInclude={handleTabToggleInclude}
          onToggleBrowser={() => setShowDocBrowser((v) => !v)}
          onUploadClick={() => setShowUpload((v) => !v)}
        />
      )}

      {/* Mobile tab bar — visible <md only. Lets students on a shared
          phone (Jutland brief: "one phone per three students") swap
          between chat and the workspace (problem statement / Vis
          markers / Boldkast sim) without cramming both into 350px.
          Above md the tab bar is hidden and both panels render
          side-by-side. */}
      {showWorkspace && (
        <div className="flex md:hidden border-b bg-muted/30" role="tablist" aria-label={t("tabsLabel")}>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === "chat"}
            onClick={() => chooseMobileTab("chat")}
            className={`flex-1 px-4 py-2 text-sm font-medium ${
              mobileTab === "chat"
                ? "border-b-2 border-primary text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {t("tabChat")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === "workspace"}
            onClick={() => chooseMobileTab("workspace")}
            className={`flex-1 px-4 py-2 text-sm font-medium ${
              mobileTab === "workspace"
                ? "border-b-2 border-primary text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {t("tabWork")}
          </button>
        </div>
      )}

      {/* PEDCTX — stack chat above workspace below md; side-by-side md+.
          Original was always flex-row, which crammed both columns on
          phones / iPad portrait. md:flex-row lets the AIPLA workspace
          drop below the chat on smaller screens instead of hiding.
          When showWorkspace, the mobile tab bar above gates which
          column is visible <md; both are always visible md+. */}
      <div data-workspace-row className="flex min-h-0 flex-1 flex-col md:flex-row">
        {showDocumentUI && showDocBrowser && (
          <aside className="flex w-64 shrink-0 flex-col overflow-hidden border-r bg-muted/30">
            <div className="border-b px-3 py-2">
              <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{t("sessions")}</p>
              <div className="mt-1 max-h-40 overflow-y-auto">
                <SkillSessionPanel
                  sessions={sessions}
                  activeSessionId={sessionId}
                  isLoading={sessionsLoading}
                  onSelectSession={handleSelectSession}
                  onDelete={(sid) => void handleDeleteSkillSession(sid)}
                />
              </div>
            </div>
            <DocListView uid={user.uid} onDocClick={handleDocClick} />
            {showUpload && (
              <div className="border-t">
                <UploadDropZone skillId={skillId} />
              </div>
            )}
            {/* MULTI-SURFACE-A2UI M3: sidebar surface mount — only visible
                when agent populates the surface. Sits below the doc list +
                upload zone so it doesn't disturb the existing sidebar UX. */}
            <SidebarSurfaceRegion sessionId={sessionId ?? agentSessionId} />
          </aside>
        )}

        {showDocumentUI && activeTabId && (
          <div className="flex w-1/2 shrink-0 flex-col overflow-hidden border-r">
            <div className="min-h-0 flex-1 overflow-auto">
              <DocumentPanel docId={activeTabId} />
            </div>
            <DocumentHistoryPanel
              documentId={activeTabId}
              activeSessionId={sessionId}
              currentUserUid={user.uid}
              onSelectSession={handleSelectSession}
              onNewSession={handleNewSession}
              onDeleteActive={handleNewSession}
            />
          </div>
        )}

        {/* MULTI-SURFACE-A2UI M3: workspace surface mount — takes the
            doc-panel slot when no doc tab is active AND the agent has
            published a workspace tree. Hidden in both other cases. */}
        {!activeTabId && (
          <WorkspaceSurfaceRegion sessionId={sessionId ?? agentSessionId} />
        )}

        {/* min-h-0 is load-bearing: without it the flex column can grow
            past its parent's height, pushing the input footer below the
            viewport. ChatMessageList's overflow-y-auto only works when
            this parent allows shrink-below-content-size. Fix for the
            "can't see the input" UX bug 2026-05-20. */}
        <div
          className={`min-w-0 min-h-0 flex-1 flex-col ${
            // Mobile gate: only show chat column when the chat tab is
            // active. md+ ignores this — both panels render. When the
            // workspace isn't AIPLA-shaped (non-anon-group or different
            // skill), the gate never fires so chat is always visible.
            showWorkspace && mobileTab !== "chat" ? "hidden" : "flex"
          } ${
            // Resize fullscreen gate: when the workspace is at ratio
            // 1.0 (chat hidden by user choice), drop the chat column
            // on md+ so the workspace takes the whole row. Below md
            // ignored (chat still visible via the mobile tab pattern).
            workspaceFullscreen ? "md:hidden" : "md:flex"
          }`}
        >
          {showResumeBanner && (
            <div className="px-4 pt-3">
              <ResumeWelcomeBanner onDismiss={() => setShowResumeBanner(false)} />
            </div>
          )}
          {/* 1.1.12 — the persona now appears as a hero avatar inside the
              welcome/intro block (PinnedWelcome) rather than a horizontal
              header strip, so it reads bigger without adding a vertical bar.
              The per-bubble avatar still reinforces it on each turn. */}
          {/* The auto-read toggle moved into the SkillsBar header (2026-06-13)
              so it no longer claims a horizontal row above the transcript. */}
          <SaveNotesProvider value={progressActivityId ? saveNotesAction : null}>
          <ChatMessageList
            messages={messages}
            // 1.1.63 M4 — the read-aloud voice resolves from THIS activity's
            // language and persona, not the skill's. Distinct ids since ALS-1 M0.
            activityId={activityId}
            // initialMessages are the persisted history fetched by
            // useSessionMessages(sessionId). They're only relevant when the
            // user RESUMED an existing session — in that case the live
            // `messages` array is empty until the first new turn, so the
            // history fills the gap. When the URL is written back mid-chat
            // (fresh chat → server assigns sessionId → URL update), the
            // history fetch returns the same messages that are ALREADY in
            // live `messages` — duplicating every bubble. `enteredViaResume`
            // distinguishes the two cases.
            initialMessages={
              // 1.1.145 M2 — a group session renders the shared transcript
              // (folded with this device's live block by ChatMessageList). The
              // greet shows until the first refetch carries its persisted copy.
              groupShared
                ? initialMessages.length > 0 || !proactiveGreetMessage
                  ? initialMessages
                  : [proactiveGreetMessage]
                : // For a fresh chat (no resume) prepend the proactive-greet
                  // message if it arrived. For a resumed session, the
                  // historical greet is already in `initialMessages` from
                  // useSessionMessages — no need to splice again.
                  enteredViaResume
                  ? initialMessages
                  : proactiveGreetMessage
                    ? [proactiveGreetMessage]
                    : undefined
            }
            sharedTranscript={groupShared ? sharedTranscriptOpts : undefined}
            interactionsTruncated={(enteredViaResume || groupShared) && interactionsTruncated}
            skillInitialMessage={skillInitialMessage}
            activityOpening={currentOpening?.opening}
            activityTitle={currentOpening?.title}
            onStarterPrompt={handleStarterPrompt}
            starterPromptsDisabled={isLoading || greetLoading || groupTurnInFlight || Boolean(error)}
            historyError={historyError}
            toolCalls={toolCalls}
            thinkingContent={thinkingContent}
            isThinking={isThinking}
            isLoading={isLoading}
            greetLoading={greetLoading}
            error={error}
            skillId={skillId}
            skillDisplayName={displayName}
            persona={activePersona}
            userInitial={userInitial}
            userDisplayName={userDisplayName}
            stageLabel={stageText}
            onAction={handleAction}
            mcpServerIds={mcpServerIds}
            sessionId={sessionId ?? agentSessionId}
            onChatMessage={handleIframeChatMessage}
            navigateToBlock={openNamedDocument}
            errorBanner={
              error ? (
                <StreamErrorBanner
                  error={error}
                  onRetry={handleRetry}
                  onDismiss={clearError}
                />
              ) : undefined
            }
          />
          </SaveNotesProvider>

          <footer className="border-t p-3">
            {imagesAllowed && (
              <ImageStagingRow
                staged={images.staged}
                notice={images.notice}
                onRemove={images.remove}
                large={photoView}
                lang={composerVoice.tts.language}
              />
            )}
            {composerVoice.capabilities.recording && (
              <div className="mb-2">
                <LessonRecordingPanel
                  lang={composerVoice.tts.language ?? "da"}
                  disabled={inputDisabled || dictationOwnMic}
                  onRecorderChange={setLessonRecorder}
                  onNotice={setVoiceNotice}
                  activityId={activityId}
                />
              </div>
            )}
            {/* 2026-11-26 — a busy (quota) answer anywhere on this page: wait a
                moment, and the time to tell the teacher. Hidden while the
                chat's own error banner already says busy. */}
            <BusyNotice locale={locale} hidden={error?.code === "busy"} />
            {voiceNotice && (
              <p className="mb-2 text-xs text-muted-foreground">{voiceNotice}</p>
            )}
            {stall === "slow" && (
              // 1.1.131 M2 — the run started and then went quiet for 15 s.
              // Say so, quietly, before the student decides the tutor is dead.
              <p role="status" className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
                {t("stallSlow")}
              </p>
            )}
            {stall === "stalled" && (
              // 45 s: offer a retry that aborts the stalled run first, so it
              // cannot double the turn the way re-typing the question does.
              <p role="status" className="mb-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span>{t("stallStalled")}</span>
                <button
                  type="button"
                  onClick={() => void retryStalled()}
                  className="rounded border px-2 py-0.5 text-xs text-foreground hover:bg-muted"
                >
                  {t("stallRetry")}
                </button>
              </p>
            )}
            {tidyingUp ? (
              // COMPACTION-LATENCY M2 — the answer is done; only history
              // housekeeping remains, so the composer is already re-enabled.
              // Saying so beats silently getting out of the way.
              <p className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
                {t("tidyingUp")}
              </p>
            ) : (
              compactions.length > 0 && (
                // The student still sees the full transcript above, but the
                // tutor now works from a summary of the older turns. Without
                // this line a degraded answer is indistinguishable from a
                // good one.
                <p className="mb-2 text-xs text-muted-foreground">
                  {t("compacted", { count: compactions[compactions.length - 1].eventsCompacted })}
                </p>
              )
            )}
            {refusedHold !== null && queuedMessage && (
              <p role="status" className="mb-2 text-xs text-muted-foreground">
                {t("turnRefused")}
              </p>
            )}
            {groupTurnInFlight ? (
              <p className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden />
                {queuedMessage ? t("classmateQueued") : t("classmateAsking")}
              </p>
            ) : (
              groupActiveDevices > 1 && (
                <p className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                  <span
                    className="inline-block h-2 w-2 rounded-full bg-emerald-500"
                    aria-hidden
                  />
                  {t("groupHere", { count: groupActiveDevices })}
                </p>
              )
            )}
            {photoView && (
              <PhotoCaptureButton
                onFiles={(files) => void images.addFiles(files)}
                disabled={inputDisabled}
                full={images.count >= MAX_IMAGES}
                lang={composerVoice.tts.language ?? "da"}
              />
            )}
            <SymbolStrip
              id="composer-symbol-strip"
              open={symbolStrip.open}
              onInsert={insertSymbol}
              disabled={inputDisabled}
              lang={composerVoice.tts.language}
            />
            <form
              className="flex items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (inputDisabled) return;
                void handleSend();
              }}
            >
              {/* The photo view has its own big button above; two ways to the
                  same picker on one row is the clutter it exists to remove. */}
              {imagesAllowed && !photoView && (
                <ImageUploadButtons
                  onFiles={(files) => void images.addFiles(files)}
                  disabled={inputDisabled}
                  full={images.count >= MAX_IMAGES}
                  lang={composerVoice.tts.language ?? "da"}
                />
              )}
              <VoiceComposerControls
                skillId={skillId}
                lang={composerVoice.tts.language ?? "da"}
                voiceInputEnabled={composerVoice.capabilities.voiceInput && composerVoice.stt.provider !== "disabled"}
                disabled={inputDisabled}
                lessonRecorder={lessonRecorder}
                onOwnMicChange={setDictationOwnMic}
                onTranscript={(t) => setDraft((d) => (d.trim() ? `${d} ${t}` : t))}
                onNotice={setVoiceNotice}
              />
              <SymbolStripToggle
                controlsId="composer-symbol-strip"
                open={symbolStrip.open}
                onToggle={symbolStrip.toggle}
                disabled={inputDisabled}
                lang={composerVoice.tts.language}
              />
              {isAnonymousGroupAuthMode() && <CallTeacherButton disabled={inputDisabled} />}
              {/* text-base (16px) below sm is load-bearing, not styling: iOS
                  Safari force-zooms the page on focus for ANY input under 16px
                  and never zooms back, which wrecks the pinned-composer layout
                  for the rest of the lesson. min-w-0 lets the input actually
                  shrink — flex items default to min-width:auto, and an <input>
                  resolves that to its intrinsic ~20-character width, which on a
                  390px phone pushes Send off the row. */}
              <input
                ref={composerInputRef}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                // 1.1.85 M2 — paste a screenshot straight into the conversation.
                // Scoped to the composer rather than a document listener: a
                // global handler would fight text paste inside the writing
                // element and the table, both of which are on this page.
                // Gated on the same flag as the upload buttons, so a skill
                // that cannot take images does not silently swallow a paste.
                onPaste={imagesAllowed && !inputDisabled ? images.handlePaste : undefined}
                placeholder={t("placeholder")}
                className="min-w-0 flex-1 rounded-md border px-3 py-2 text-base sm:text-sm"
                // 1.1.154 M1 — stay typable while the tutor streams; submit is
                // still guarded by `inputDisabled`.
                disabled={error !== null}
              />
              {isLoading ? (
                <button
                  type="button"
                  onClick={stop}
                  className="rounded-md border px-3 py-2 text-sm"
                >
                  {t("stop")}
                </button>
              ) : (
                <button
                  type="submit"
                  className="rounded-md bg-primary px-3 py-2 text-sm text-primary-foreground"
                  disabled={(!draft.trim() && images.count === 0) || inputDisabled}
                >
                  {t("send")}
                </button>
              )}
            </form>
          </footer>
        </div>

        {/* PEDCTX M2 — AIPLA workspace pane for anon-group +
            problem-set-hints. Sits as a sibling of the chat column so
            the two share the row (60/40 on lg+). M3 fills with the
            problem statement; M5 stretch adds the progress checklist;
            the Boldkast sim lands here later in the buffer week.
            Other auth modes and other skills keep the inherited
            DocumentPanel / WorkspaceSurfaceRegion behaviour above. */}
        {/* TAA-1 workspace composer (generalized): ONE WorkspaceShell driven
            by config — a registered sim block (dispatched by slug) OR, for a
            no-sim concept activity, the teacher-authored checklist. The gate
            (showWorkspace) is config-driven; no per-element shell duplication.
            Adding a non-sim element composes here from config — the next one is
            the questionSet element (1.1.78), a workspace renderer like the rest;
            A2UI stays off (see question-set-element.md, Standards compliance). */}
        {showWorkspace && (
          <WorkspaceShell
            hideOnMobile={mobileTab !== "workspace"}
            ratio={workspaceRatio}
            onRatioChange={setWorkspaceRatio}
            side={workFirst ? "left" : "right"}
          >
            <DocumentRequestProvider value={docRequests}>
            <TutorNotesBridgeProvider value={notesBridge}>
            {workspaceKind !== "none" && (
              // USR-1 (2026-06-25): ONE sim render path. Every workspace surface
              // — a vetted sim artefact, the 1.1.38 element tools, and the
              // documents panel (1.1.33) — renders through the single generic
              // StudentWorkspace mount, the same component the builder preview
              // uses (1.1.40) so the two can't drift. The slug-driven bespoke
              // sim frames (Boldkast/LED-Planck/KineBot) are gone.
              <StudentWorkspace
                skillId={skillId}
                sessionId={sessionId ?? agentSessionId}
                sandboxOrigin={BOLDKAST_SANDBOX_ORIGIN}
                artefact={activeArtefact}
                checklist={activeChecklist}
                table={activeTable}
                chart={activeChart}
                calculator={activeCalculator}
                note={activeNote}
                writing={activeWriting}
                activityTitle={activeTitle}
                solution={activeSolution}
                document={activeDocument}
                conceptMap={activeConceptMap}
                conceptMapNodeStates={conceptNodeStates}
                checklistItemStates={checklistItemStates}
                onDocumentActiveChange={handleWorkbenchActiveDoc}
                materials={activeMaterials}
                images={uploadedImages}
                activityId={progressActivityId}
                onRegisterArtefactFlush={(fn) => {
                  artefactFlushRef.current = fn;
                }}
              />
            )}
            {/* Documents for the legacy sim frames + chat-only activities. The
                generic StudentWorkspace renders its own (guarded so they never
                double up). Self-hides when there are no materials/uploads. */}
            {usesStudentWorkspace ? null : (
              <DocumentsPanel
                materials={activeMaterials}
                images={uploadedImages}
                activityId={activityId}
              />
            )}
            </TutorNotesBridgeProvider>
            </DocumentRequestProvider>
          </WorkspaceShell>
        )}
      </div>
      <LatencyHUD />
      {/* MULTI-SURFACE-A2UI M3: modal surface mount — fixed-position
          overlay at page root. Only visible when populated; M4 will wire
          the user-gesture guard so the agent can't pop one unprompted. */}
      <ModalSurfaceRegion sessionId={sessionId ?? agentSessionId} />
    </main>
    </SurfaceRegistryProvider>
    </LocaleProvider>
  );
}
