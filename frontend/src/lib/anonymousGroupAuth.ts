/**
 * Anonymous group-ID auth helpers (sprint 2.11, M3).
 *
 * Mirrors `localMode.ts`'s shape — a tiny module so tests + components
 * can read auth-mode + persisted-token from one place. The actual
 * state machine lives in `contexts/AnonymousGroupAuthProvider.tsx`;
 * this module is the pure storage + env-var layer.
 *
 * Storage policy: ``sessionStorage`` (NOT ``localStorage``). Anonymous
 * sessions are intentionally short-lived — closing the tab discards
 * the token. Forks that want persistence across tabs should use a
 * different auth mode.
 */

/** Storage key the provider writes its token+uid+expires_at to. */
export const ANON_GROUP_TOKEN_STORAGE_KEY = "aitana:anon_group_session";

/**
 * Returns ``true`` when ``NEXT_PUBLIC_AUTH_MODE`` is set to the
 * anonymous-group-id value. False otherwise (default Firebase /
 * LOCAL_MODE branches keep working).
 *
 * Truthy values for the env var: the exact string
 * ``"anonymous_group_id"`` only — keeps the mode switch unambiguous.
 */
export function isAnonymousGroupAuthMode(): boolean {
  const raw = (process.env.NEXT_PUBLIC_AUTH_MODE ?? "").trim().toLowerCase();
  return raw === "anonymous_group_id";
}

/** Persisted shape written to sessionStorage. */
export interface PersistedGroupSession {
  token: string;
  uid: string;
  /** Unix seconds at which the token expires. */
  expires_at: number;
  /** The group code the student joined with (e.g. "ABCD-1234").
   * Stored so the UI can show "Logged in as GROUP-CODE" without
   * decoding the JWT. Added 2026-06-01; absent in sessions stored
   * before then (treat as null). */
  group_code?: string | null;
  /** Group's permitted skill IDs. Frontend filters the SkillsBar to this
   * set so anonymous-group users only see skills they can actually
   * invoke (added 2026-05-20). Empty array is treated as "no filter"
   * for back-compat with sessions stored before the field existed. */
  skill_ids?: string[];
  /** ADK session id from the student's most recent active session for
   * this group code (1.F). Null on the first join; set on re-joins
   * within 30 days. The chat page uses this to resume the prior
   * conversation instead of starting a blank session. */
  resumedSessionId?: string | null;
  /** Human-readable class name (e.g. "Hold 9A"). Null for unbound codes
   * or sessions stored before this field was added (2026-06-01). */
  class_name?: string | null;
  /** Firestore class_id for the bound class. Null for unbound codes. */
  class_id?: string | null;
}

/**
 * Read the persisted group session if present + still fresh.
 *
 * Returns ``null`` when:
 *   - SSR (no window / sessionStorage)
 *   - Nothing stored
 *   - Stored payload is malformed (treated as no session)
 *   - ``expires_at`` is in the past (stale token is purged + null returned)
 */
export function readStoredGroupSession(): PersistedGroupSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(ANON_GROUP_TOKEN_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as PersistedGroupSession;
    if (
      typeof parsed.token !== "string" ||
      typeof parsed.uid !== "string" ||
      typeof parsed.expires_at !== "number"
    ) {
      window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
      return null;
    }
    // Back-compat: skill_ids was added 2026-05-20. Sessions stored
    // before then don't have it; normalise to empty array (= no filter).
    if (!Array.isArray(parsed.skill_ids)) {
      parsed.skill_ids = [];
    }
    // Stale → drop + treat as no session.
    if (parsed.expires_at <= Date.now() / 1000) {
      window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
    return null;
  }
}

/**
 * Read the persisted session WITHOUT purging on expiry.
 *
 * Unlike {@link readStoredGroupSession}, this returns the session even when
 * `expires_at` is in the past — because the token-refresh path
 * (`groupTokenClient.refreshGroupSession`) deliberately trades an
 * **expired-but-valid-signature** token for a fresh one (the backend's
 * `refresh_group_token` decodes with `verify_exp=False`). The eager purge in
 * `readStoredGroupSession` would otherwise destroy the only credential we can
 * refresh with — which is exactly how a lapsed token turned into an
 * unrecoverable 401 loop. Still returns null on SSR / nothing-stored /
 * malformed payload.
 */
export function readStoredGroupSessionRaw(): PersistedGroupSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(ANON_GROUP_TOKEN_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as PersistedGroupSession;
    if (
      typeof parsed.token !== "string" ||
      typeof parsed.uid !== "string" ||
      typeof parsed.expires_at !== "number"
    ) {
      window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
      return null;
    }
    if (!Array.isArray(parsed.skill_ids)) {
      parsed.skill_ids = [];
    }
    return parsed;
  } catch {
    window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
    return null;
  }
}

/** Persist a freshly-minted session. */
export function writeStoredGroupSession(session: PersistedGroupSession): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    ANON_GROUP_TOKEN_STORAGE_KEY,
    JSON.stringify(session),
  );
  // A new session (a join, or a refresh that succeeded) ends any "ended".
  window.sessionStorage.removeItem(ANON_GROUP_ENDED_STORAGE_KEY);
}

/**
 * Marks that THIS TAB's group session ended for good: the code was revoked or
 * ran out (a "Try as student" preview lasts one day). Tab-scoped, like the
 * token.
 *
 * Why it exists: once the token is gone, `getIdToken` used to fall through to
 * Firebase, and a teacher is always signed in to Firebase in the browser where
 * they pressed "Try as student". The student page then kept running on the
 * TEACHER's login: on 2026-11-27 a preview tab left open overnight sent 248
 * group-pulse calls that 404'd as "not a group-auth user" and sim pushes that
 * 500'd as "session does not belong to user", and the page said nothing. With
 * the marker set, the group-scoped token lookup returns null instead, and the
 * chat page shows that the session has ended.
 */
export const ANON_GROUP_ENDED_STORAGE_KEY = "aitana:anon_group_ended";

export interface EndedGroupSession {
  group_code: string | null;
}

export function markGroupSessionEnded(groupCode: string | null | undefined): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    ANON_GROUP_ENDED_STORAGE_KEY,
    JSON.stringify({ group_code: groupCode ?? null }),
  );
}

export function readEndedGroupSession(): EndedGroupSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(ANON_GROUP_ENDED_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<EndedGroupSession>;
    return { group_code: typeof parsed.group_code === "string" ? parsed.group_code : null };
  } catch {
    return { group_code: null };
  }
}

/** Clear the persisted session (used by clearStoredToken + markExpired). */
export function clearStoredGroupSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(ANON_GROUP_TOKEN_STORAGE_KEY);
}

/**
 * Normalise a user-typed group code to the canonical wire shape.
 *
 * The backend mints codes in the form ``XXXX-XXXX`` using uppercase
 * letters + digits, no ambiguous chars (``0/O/1/I``). Users typing on
 * a phone or copying from a chat often send lowercase or extra
 * whitespace. We strip + uppercase here so the backend match is
 * deterministic.
 */
export function normalizeGroupCode(input: string): string {
  let code = input.trim();
  // A pasted join LINK (`https://…/group?code=bright-fox-42`) is reduced to its
  // code. 2026-09-22: one reached the server whole and 401'd a student who had
  // the right code in their hand (1.1.133; the server now does the same).
  const m = /[?&]code=([^&#\s]+)/i.exec(code);
  if (m) code = decodeURIComponent(m[1]);
  return code.trim().toUpperCase();
}

/** 1.1.133 — a teacher's "Try as student" group. Mirrors
 *  `auth.group_id_auth.PREVIEW_CODE_PREFIX`. */
export const PREVIEW_CODE_PREFIX = "preview-";

/** Where a preview join may land: a same-origin student chat path, nothing else.
 *  Anything with a scheme, a protocol-relative `//`, or outside `/chat/` is
 *  rejected so `?next=` can never be used as an open redirect. */
export function safePreviewNext(next: string | null): string | null {
  if (!next) return null;
  if (!next.startsWith("/chat/") || next.startsWith("//") || next.includes("\\") || /^[a-z]+:/i.test(next)) {
    return null;
  }
  return next;
}
