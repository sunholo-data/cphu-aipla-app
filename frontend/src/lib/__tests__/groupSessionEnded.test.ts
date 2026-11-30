/**
 * A tab whose group session ENDED never borrows the Firebase (teacher) login.
 *
 * Prod, 2026-11-27: a "Try as student" tab left open overnight outlived its
 * one-day preview code. The refresh 401'd, the token was cleared, and
 * `getIdToken` fell through to Firebase, where the teacher who opened the
 * preview was signed in. The student page then ran on the TEACHER's login for
 * ~80 minutes (248 pulse 404s "not a group-auth user", sim pushes 500 "session
 * does not belong to user") and said nothing.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const teacherGetIdToken = vi.fn(async () => "teacher.firebase.jwt");

vi.mock("firebase/app", () => ({
  getApps: () => [{}],
  initializeApp: () => ({}),
}));
vi.mock("firebase/firestore", () => ({ getFirestore: () => ({}) }));
vi.mock("firebase/auth", () => ({
  GoogleAuthProvider: class {},
  getAuth: () => ({ currentUser: { getIdToken: teacherGetIdToken } }),
  signInWithPopup: vi.fn(),
  signInWithRedirect: vi.fn(),
  applyActionCode: vi.fn(),
  confirmPasswordReset: vi.fn(),
  getIdTokenResult: vi.fn(),
  onAuthStateChanged: vi.fn(),
  onIdTokenChanged: vi.fn(),
  sendPasswordResetEmail: vi.fn(),
  signInWithEmailAndPassword: vi.fn(),
  signOut: vi.fn(),
  verifyPasswordResetCode: vi.fn(),
}));

const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

const TOKEN_KEY = "aitana:anon_group_session";
const EXPIRED = {
  token: "old.jwt",
  uid: "anon-previewcalmfox12",
  expires_at: Date.now() / 1000 - 100,
  group_code: "preview-calm-fox-12",
  skill_ids: [],
};

beforeEach(() => {
  vi.resetModules();
  fetchMock.mockReset();
  teacherGetIdToken.mockClear();
  sessionStorage.clear();
  vi.stubEnv("NEXT_PUBLIC_AUTH_MODE", "anonymous_group_id");
  vi.stubEnv("NEXT_PUBLIC_FIREBASE_API_KEY", "test-key");
  vi.stubEnv("NEXT_PUBLIC_FIREBASE_PROJECT_ID", "test-project");
});

function revoked() {
  return { ok: false, status: 401, json: async () => ({ detail: "group expired" }) } as Response;
}

describe("a group session that ended", () => {
  it("is marked, with its code, when the refresh is terminal", async () => {
    sessionStorage.setItem(TOKEN_KEY, JSON.stringify(EXPIRED));
    fetchMock.mockResolvedValueOnce(revoked());
    const { refreshGroupSession } = await import("@/lib/groupTokenClient");
    const { readEndedGroupSession } = await import("@/lib/anonymousGroupAuth");

    expect(await refreshGroupSession()).toBeNull();
    expect(readEndedGroupSession()).toEqual({ group_code: "preview-calm-fox-12" });
  });

  it("sends no token, not the teacher's, on every call after it ended", async () => {
    sessionStorage.setItem(TOKEN_KEY, JSON.stringify(EXPIRED));
    fetchMock.mockResolvedValueOnce(revoked());
    const { getIdToken } = await import("@/lib/firebase");

    expect(await getIdToken()).toBeNull(); // the refresh that discovers it
    expect(await getIdToken()).toBeNull(); // and every call after
    expect(await getIdToken()).toBeNull();
    expect(teacherGetIdToken).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("is cleared by a new join, and a never-joined tab still uses Firebase", async () => {
    const { markGroupSessionEnded, readEndedGroupSession, writeStoredGroupSession } = await import(
      "@/lib/anonymousGroupAuth"
    );
    markGroupSessionEnded("ABCD-1234");
    writeStoredGroupSession({ ...EXPIRED, token: "new.jwt", expires_at: Date.now() / 1000 + 3600 });
    expect(readEndedGroupSession()).toBeNull();

    sessionStorage.clear();
    const { getIdToken } = await import("@/lib/firebase");
    expect(await getIdToken()).toBe("teacher.firebase.jwt");
  });
});
