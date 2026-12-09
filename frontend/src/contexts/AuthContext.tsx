"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useState,
} from "react";
import {
  AnonymousGroupAuthProvider,
  useAnonymousGroupAuth,
} from "@/contexts/AnonymousGroupAuthProvider";
import { isAnonymousGroupAuthMode } from "@/lib/anonymousGroupAuth";
import {
  getIdToken as fbGetIdToken,
  signInWithGoogle as fbSignInWithGoogle,
  signInWithGoogleRedirect as fbSignInWithGoogleRedirect,
  signOut as fbSignOut,
  subscribeToAuthState,
  type User,
} from "@/lib/firebase";
import {
  isLocalMode,
  LOCAL_MODE_STUB_TOKEN,
  LOCAL_MODE_WORKSHOP_USER,
} from "@/lib/localMode";
import {
  fetchOidcSession,
  isOidcEnabled,
  oidcProfileToUser,
  signOutOidc,
} from "@/lib/oidcClient";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  getIdToken: () => Promise<string | null>;
  signIn: () => Promise<void>;
  signInWithRedirect: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** Build a Firebase-User-shaped stub for LOCAL_MODE. Consumers reading
 * `uid` / `email` / `displayName` get what they expect; methods on the
 * real SDK aren't present (which is correct — LOCAL_MODE has no SDK). */
function buildLocalModeStubUser(): User {
  return {
    uid: LOCAL_MODE_WORKSHOP_USER.uid,
    email: LOCAL_MODE_WORKSHOP_USER.email,
    displayName: LOCAL_MODE_WORKSHOP_USER.displayName,
    photoURL: LOCAL_MODE_WORKSHOP_USER.photoURL,
  } as unknown as User;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  // Anonymous group-ID mode (sprint 2.11) — checked FIRST so forks
  // can opt into it without also unsetting NEXT_PUBLIC_LOCAL_MODE in
  // their deployment. Wraps in AnonymousGroupAuthProvider, then
  // adapts the group-auth state to the platform's AuthContext shape.
  if (isAnonymousGroupAuthMode()) {
    return (
      <AnonymousGroupAuthProvider>
        <AnonymousGroupAuthAdapter>{children}</AnonymousGroupAuthAdapter>
      </AnonymousGroupAuthProvider>
    );
  }

  // LOCAL_MODE: mount immediately with a deterministic stub identity.
  // No Firebase listeners, no loading flicker, no sign-in screen.
  if (isLocalMode()) {
    return (
      <AuthContext.Provider
        value={{
          user: buildLocalModeStubUser(),
          loading: false,
          getIdToken: async () => LOCAL_MODE_STUB_TOKEN,
          signIn: async () => {},
          signInWithRedirect: async () => {},
          signOut: async () => {},
        }}
      >
        {children}
      </AuthContext.Provider>
    );
  }

  return <FirebaseAuthProvider>{children}</FirebaseAuthProvider>;
}

/** Bridge AnonymousGroupAuth state to the main AuthContext shape so
 * the rest of the app (e.g. `useAuth().user`) doesn't need to branch
 * on auth mode. signIn/signOut are no-ops here — students reach the
 * sign-in state via the `/group` page, not via a button. */
function AnonymousGroupAuthAdapter({ children }: { children: ReactNode }) {
  const group = useAnonymousGroupAuth();
  const user: User | null = group.user
    ? ({
        uid: group.user.uid,
        email: group.user.email,
        displayName: group.user.displayName,
        photoURL: group.user.photoURL,
      } as unknown as User)
    : null;
  return (
    <AuthContext.Provider
      value={{
        user,
        // `loading` MUST track hydration, not be hardcoded false (2026-08-13).
        //
        // The group session lives in sessionStorage and is read back in a mount
        // effect, so on the very first render `user` is null even for a student
        // who is perfectly signed in. Reporting `loading: false` there told
        // every consumer "auth has settled, and there is nobody" — and the chat
        // page's `if (!loading && !user) router.replace("/")` believed it and
        // redirected before hydration could land.
        //
        // In-app navigation hid this completely: the provider is already
        // mounted, so `user` is populated and nothing redirects. Only a COLD
        // load or a reload of a /chat URL hit it — which on a phone is the
        // common case, not the edge one. iOS evicts backgrounded tabs and
        // reloads them on return, and backgrounding is exactly what taking a
        // photo of your work does. The student came back to the home page with
        // their session intact and no explanation.
        //
        // Costs one "Loading…" frame on first paint. That is the correct
        // trade: the alternative is asserting a fact we have not checked yet.
        loading: !group.hydrated,
        getIdToken: async () => group.token,
        // No interactive sign-in — the /group page handles join.
        signIn: async () => {},
        signInWithRedirect: async () => {},
        // Sign-out drops the sessionStorage token and returns to /group.
        signOut: async () => {
          group.clearStoredToken();
        },
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

function FirebaseAuthProvider({ children }: { children: ReactNode }) {
  const oidcEnabled = isOidcEnabled();
  const [firebaseUser, setFirebaseUser] = useState<User | null>(null);
  const [firebaseResolved, setFirebaseResolved] = useState(false);
  const [oidcUser, setOidcUser] = useState<User | null>(null);
  const [oidcResolved, setOidcResolved] = useState(!oidcEnabled);

  useEffect(() => {
    const unsubscribe = subscribeToAuthState((nextUser) => {
      setFirebaseUser(nextUser);
      setFirebaseResolved(true);
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    if (!oidcEnabled) {
      setOidcResolved(true);
      return;
    }
    let cancelled = false;
    void fetchOidcSession().then((profile) => {
      if (cancelled) return;
      setOidcUser(profile ? oidcProfileToUser(profile) : null);
      setOidcResolved(true);
    });
    return () => {
      cancelled = true;
    };
  }, [oidcEnabled]);

  const user = oidcUser ?? firebaseUser;
  const loading = !user && (!firebaseResolved || !oidcResolved);

  async function handleSignOut(): Promise<void> {
    if (oidcUser) {
      const { endSessionUrl } = await signOutOidc(true);
      setOidcUser(null);
      if (endSessionUrl && typeof window !== "undefined") {
        window.location.assign(endSessionUrl);
        return;
      }
    }
    await fbSignOut();
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        getIdToken: fbGetIdToken,
        signIn: fbSignInWithGoogle,
        signInWithRedirect: fbSignInWithGoogleRedirect,
        signOut: handleSignOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
