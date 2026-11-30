import { type FirebaseApp, getApps, initializeApp } from "firebase/app";
import {
  applyActionCode,
  type Auth,
  confirmPasswordReset,
  getAuth,
  getIdTokenResult,
  GoogleAuthProvider,
  onAuthStateChanged,
  onIdTokenChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
  signOut as fbSignOut,
  type User,
  verifyPasswordResetCode,
} from "firebase/auth";
import { type Firestore, getFirestore } from "firebase/firestore";
import {
  isAnonymousGroupAuthMode,
  readEndedGroupSession,
  readStoredGroupSessionRaw,
} from "@/lib/anonymousGroupAuth";
import {
  GROUP_REFRESH_SKEW_SECONDS,
  refreshGroupSession,
} from "@/lib/groupTokenClient";
import { isLocalMode, LOCAL_MODE_STUB_TOKEN } from "@/lib/localMode";

const firebaseConfig = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
  storageBucket: process.env.NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
};

let appInstance: FirebaseApp | null = null;
let authInstance: Auth | null = null;

function isConfigured(): boolean {
  return Boolean(firebaseConfig.apiKey && firebaseConfig.projectId);
}

export function getFirebaseApp(): FirebaseApp | null {
  // LOCAL_MODE: no Firebase init at all — LocalAuthProvider supplies a
  // deterministic identity. Returning null keeps existing `if (!app)`
  // branches working without further changes.
  if (isLocalMode()) return null;
  if (!isConfigured()) return null;
  if (appInstance) return appInstance;
  appInstance = getApps()[0] ?? initializeApp(firebaseConfig);
  return appInstance;
}

export function getFirebaseAuth(): Auth | null {
  if (authInstance) return authInstance;
  const app = getFirebaseApp();
  if (!app) return null;
  authInstance = getAuth(app);
  return authInstance;
}

export function subscribeToAuthState(
  callback: (user: User | null) => void,
): () => void {
  const auth = getFirebaseAuth();
  if (!auth) {
    // Not configured (e.g. build time or missing env). Report signed-out.
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(auth, callback);
}

/**
 * Subscribe to Firebase ID-TOKEN changes — fires on sign-in, sign-out, AND the
 * silent ~hourly token rotation (Firebase proactively refreshes ~5min before
 * expiry while a listener is active). `subscribeToAuthState` (onAuthStateChanged)
 * does NOT fire on rotation, so long-lived holders of a token (the AG-UI stream's
 * HttpAgent, which bakes the token into its headers) go stale after ~1h and the
 * next request 401s "Token expired". Use this to keep such a token fresh.
 *
 * The callback receives a freshly-minted token string (or null when signed out),
 * so callers don't need to re-fetch.
 */
export function subscribeToIdToken(onToken: (token: string | null) => void): () => void {
  const auth = getFirebaseAuth();
  if (!auth) {
    onToken(null);
    return () => {};
  }
  return onIdTokenChanged(auth, async (user) => {
    onToken(user ? await user.getIdToken() : null);
  });
}

export async function getIdToken(): Promise<string | null> {
  // Anonymous group-ID mode (sprint 2.11): token lives in sessionStorage,
  // written by AnonymousGroupAuthProvider. If a session exists, use it —
  // this covers students who have joined a group (including in LOCAL_MODE).
  // If no session exists, fall through: LOCAL_MODE can still supply the
  // workshop stub for teacher routes that don't require a group session.
  if (isAnonymousGroupAuthMode()) {
    // This tab's group session ended (code revoked, preview ran out): send no
    // token rather than whoever is signed in to Firebase in this browser — on a
    // "Try as student" tab that is the teacher (markGroupSessionEnded).
    if (readEndedGroupSession()) return null;
    // Read WITHOUT the expiry purge so an at/near-expiry token can still be
    // refreshed (the refresh endpoint accepts an expired-but-valid-signature
    // token). If it's safely in-window, use it as-is; otherwise refresh first
    // so no request goes out with a dead token (returns null only when the
    // code is terminally revoked/expired).
    const session = readStoredGroupSessionRaw();
    if (session?.token) {
      if (session.expires_at > Date.now() / 1000 + GROUP_REFRESH_SKEW_SECONDS) {
        return session.token;
      }
      const refreshed = await refreshGroupSession();
      return refreshed?.token ?? null;
    }
  }
  // LOCAL_MODE: every request sends the well-known stub token so the
  // backend's auth/local_mode_stub.py grants it. fetchWithAuth wires this
  // into the Authorization header on every /api/proxy/* request.
  if (isLocalMode()) return LOCAL_MODE_STUB_TOKEN;
  const auth = getFirebaseAuth();
  if (!auth?.currentUser) return null;
  return auth.currentUser.getIdToken();
}

/**
 * Always show Google's account chooser, never sign straight through.
 *
 * Without this, Google auto-selects when the browser holds exactly ONE session
 * — so a teacher who is signed into a personal Gmail clicks "Sign in with
 * Google", sees no chooser, and lands back in the app under the wrong address.
 * There is then no affordance anywhere in the product to switch: signing out
 * and clicking sign-in again reruns the same silent auto-select.
 *
 * That is not hypothetical. A KU professor was invited to the register as
 * `<name>@ind.ku.dk`, was auto-signed-in as a personal Gmail that carries no
 * grant, and hit 402 on every paid surface. From his side the app simply
 * refused to believe who he was — he reported "I tried to log in under my KU
 * address but the old name comes up as email", which is precisely what silent
 * auto-select looks like from the outside.
 *
 * The cost is one extra click for everyone whose only Google session is
 * already the right one. Worth it: the alternative failure is invisible,
 * self-inflicted-looking, and unrecoverable without clearing browser state.
 */
function googleProvider(): GoogleAuthProvider {
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  return provider;
}

/**
 * Sign in with Google. Prefers a popup; on Safari (which blocks third-party
 * storage the popup flow relies on unless the user clicks very recently), the
 * caller can fall back to `signInWithGoogleRedirect`. We do NOT try to detect
 * Safari automatically — popup failure is caught by the caller and re-tried
 * via redirect on that code path.
 */
export async function signInWithGoogle(): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  await signInWithPopup(auth, googleProvider());
}

export async function signInWithGoogleRedirect(): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  await signInWithRedirect(auth, googleProvider());
}

export async function signInWithEmail(email: string, password: string): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  await signInWithEmailAndPassword(auth, email, password);
}

/**
 * Send a password-reset email so a teacher can recover their own password.
 *
 * Teachers at schools with no Google identity sign in with email/password
 * (their account is minted by `aiplatform users invite-password`). Without this
 * they had no way back in after forgetting it — an admin had to mint a fresh
 * link, which is not a thing anyone should have to wait on mid-lesson.
 *
 * Deliberately resolves even when the address has no account: the caller shows
 * the same message either way, so this cannot be used to ask "does this teacher
 * have an account?". Firebase's own email-enumeration protection does the same,
 * but the guarantee should not depend on a console setting.
 */
export async function sendPasswordReset(email: string): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  try {
    await sendPasswordResetEmail(auth, email);
  } catch (err) {
    const code = (err as { code?: string })?.code ?? "";
    if (code === "auth/user-not-found" || code === "auth/invalid-email") return;
    throw err;
  }
}

/**
 * Validate a password-reset `oobCode` and return the address it belongs to.
 *
 * Used by the custom action handler at `/auth/action`. Showing the teacher
 * WHICH account they are about to set a password for matters: several pilot
 * teachers have two granted addresses (school and personal), so "which one is
 * this link for" is a real question rather than a formality.
 *
 * Throws `auth/invalid-action-code` or `auth/expired-action-code` — the caller
 * must turn both into something actionable, because a teacher who followed a
 * stale link has no idea what either means.
 */
export async function verifyResetCode(oobCode: string): Promise<string> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  return verifyPasswordResetCode(auth, oobCode);
}

/** Set the new password for a validated reset `oobCode`. */
export async function confirmResetPassword(oobCode: string, newPassword: string): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  await confirmPasswordReset(auth, oobCode, newPassword);
}

/**
 * Apply a non-reset email action code (verifyEmail, recoverEmail).
 *
 * We do not send these today, but the Firebase `callbackUri` is ONE setting for
 * every action type — pointing it at our handler routes all of them here. An
 * unhandled mode would render a blank page on a link the platform itself sent.
 */
export async function applyEmailActionCode(oobCode: string): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) throw new Error("firebase not configured");
  await applyActionCode(auth, oobCode);
}

/**
 * Get the ID token for a teacher (Firebase OAuth user).
 *
 * Unlike the shared `getIdToken()`, this function never falls through to
 * the anonymous-group sessionStorage token — teacher API calls must carry
 * a Firebase token regardless of the student auth mode the app is running in.
 */
export async function getTeacherIdToken(): Promise<string | null> {
  if (isLocalMode()) return LOCAL_MODE_STUB_TOKEN;
  const auth = getFirebaseAuth();
  if (!auth?.currentUser) return null;
  return auth.currentUser.getIdToken();
}

export async function signOut(): Promise<void> {
  const auth = getFirebaseAuth();
  if (!auth) return;
  await fbSignOut(auth);
}

/**
 * Sign out and immediately re-open Google's chooser, so a teacher who landed
 * under the wrong account can correct it from inside the product.
 *
 * Signing out of AIPLA does NOT sign anyone out of Google — that is the whole
 * trap. Before this existed the only recoveries were a private window or
 * clearing browser state, neither of which is discoverable from an error
 * message, so the affordance has to be a button next to the refusal.
 */
export async function switchGoogleAccount(): Promise<void> {
  await signOut();
  await signInWithGoogle();
}

/**
 * Whether the signed-in teacher carries the `role:researcher` custom
 * claim (sprint 1.1.5). Researchers get the cross-class Research view.
 *
 * LOCAL_MODE has no real Firebase user, so it mirrors the backend's
 * `LOCAL_MODE_RESEARCHER` switch via `NEXT_PUBLIC_LOCAL_MODE_RESEARCHER`
 * for dev. Returns false when not configured or signed out.
 */
export async function getIsResearcher(): Promise<boolean> {
  if (isLocalMode()) {
    const raw = (process.env.NEXT_PUBLIC_LOCAL_MODE_RESEARCHER ?? "").trim().toLowerCase();
    return raw === "1" || raw === "true" || raw === "yes" || raw === "on";
  }
  const auth = getFirebaseAuth();
  if (!auth?.currentUser) return false;
  const result = await getIdTokenResult(auth.currentUser);
  return result.claims.role === "researcher";
}

/**
 * Whether the current teacher carries the `programmeAdmin` custom claim
 * (PROGADMIN-1 — 1.1.76): may admit a teacher to the access register and set
 * their cap, bounded in amount and audience.
 *
 * A SEPARATE claim key from `role:researcher`, not another value of it — a
 * researcher reads the register, a programme admin writes it, and the two
 * questions have different answer sets. Compared strictly against `true` so a
 * stray truthy value in the claim blob cannot confer spend authority.
 *
 * The client gate is convenience only: every bound is re-checked server-side,
 * and `/api/programme/*` 404s a caller without the claim regardless of what
 * this returns.
 */
export async function getIsProgrammeAdmin(): Promise<boolean> {
  if (isLocalMode()) {
    const raw = (process.env.NEXT_PUBLIC_LOCAL_MODE_PROGRAMME_ADMIN ?? "").trim().toLowerCase();
    return raw === "1" || raw === "true" || raw === "yes" || raw === "on";
  }
  const auth = getFirebaseAuth();
  if (!auth?.currentUser) return false;
  const result = await getIdTokenResult(auth.currentUser);
  return result.claims.programmeAdmin === true;
}

export function getFirestoreDb(): Firestore | null {
  const app = getFirebaseApp();
  if (!app) return null;
  return getFirestore(app);
}

export function firestoreTimestampToIso(value: unknown): string | null {
  if (!value) return null;
  if (typeof value === "string") return value;
  if (typeof value === "object" && value !== null && "toDate" in value) {
    const d = (value as { toDate: () => Date }).toDate?.();
    return d instanceof Date ? d.toISOString() : null;
  }
  return null;
}

export type { User };
