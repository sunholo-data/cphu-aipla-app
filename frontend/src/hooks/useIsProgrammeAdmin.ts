"use client";

import { useEffect, useState } from "react";

import { getIsProgrammeAdmin, subscribeToAuthState } from "@/lib/firebase";
import { fetchOidcSession, isOidcEnabled } from "@/lib/oidcClient";

/**
 * Whether the current teacher carries the `programmeAdmin` role
 * (Firebase custom claim OR OIDC `identity_links.isProgrammeAdmin`).
 * Drives the write half of `/teacher/programme`: a researcher sees the same
 * surface with no buttons.
 *
 * Re-resolves on auth-state changes so the claim is picked up after a token
 * refresh — the claim takes effect on the next refresh after it is minted, so
 * a freshly granted admin who does not reload would otherwise still see the
 * read-only view. Returns false until resolved, which is the safe direction.
 */
export function useIsProgrammeAdmin(): boolean {
  const [isProgrammeAdmin, setIsProgrammeAdmin] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const resolve = () => {
      void getIsProgrammeAdmin().then(async (value) => {
        if (cancelled) return;
        if (value) {
          setIsProgrammeAdmin(true);
          return;
        }
        if (isOidcEnabled()) {
          const oidc = await fetchOidcSession();
          if (!cancelled) setIsProgrammeAdmin(oidc?.isProgrammeAdmin === true);
          return;
        }
        setIsProgrammeAdmin(false);
      });
    };
    resolve();
    const unsub = subscribeToAuthState(() => resolve());
    return () => {
      cancelled = true;
      unsub();
    };
  }, []);

  return isProgrammeAdmin;
}
