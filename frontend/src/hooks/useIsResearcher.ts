"use client";

import { useEffect, useState } from "react";

import { getIsResearcher, subscribeToAuthState } from "@/lib/firebase";
import { fetchOidcSession, isOidcEnabled } from "@/lib/oidcClient";

/**
 * Whether the current teacher carries the `role:researcher` role
 * (Firebase custom claim OR OIDC `identity_links.isResearcher`).
 * Drives visibility of the cross-class Research view.
 *
 * Re-resolves on auth-state changes so the claim is picked up after a
 * token refresh (the claim takes effect on the next refresh after an
 * admin grants it). Returns false until resolved.
 */
export function useIsResearcher(): boolean {
  const [isResearcher, setIsResearcher] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const resolve = () => {
      void getIsResearcher().then(async (value) => {
        if (cancelled) return;
        if (value) {
          setIsResearcher(true);
          return;
        }
        if (isOidcEnabled()) {
          const oidc = await fetchOidcSession();
          if (!cancelled) setIsResearcher(oidc?.isResearcher === true);
          return;
        }
        setIsResearcher(false);
      });
    };
    resolve();
    const unsub = subscribeToAuthState(() => resolve());
    return () => {
      cancelled = true;
      unsub();
    };
  }, []);

  return isResearcher;
}
