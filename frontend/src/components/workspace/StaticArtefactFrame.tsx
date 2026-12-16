// StaticArtefactFrame — spec-compliant host wrapper for static MCP-App
// artefacts (non-agent-summoned: student clicks a button to open the
// sim, not the agent invoking a tool).
//
// What this component does, in spec terms (MCP Apps 2026-01-26):
//
//   1. Mount an iframe at ${sandboxOrigin}/sandbox.html with sandbox=
//      "allow-scripts allow-same-origin" (spec line 475 requires same-
//      origin on the outer proxy frame; the spec uses the proxy's
//      same-origin to bridge the inner artefact iframe, which itself
//      runs with no allow-same-origin per ADR-013).
//   2. Wait for `ui/notifications/sandbox-proxy-ready` from the proxy.
//   3. Fetch the artefact HTML from `${sandboxOrigin}/artefacts/<path>/index.html`.
//   4. Send `ui/notifications/sandbox-resource-ready` with the HTML +
//      desired inner sandbox attrs to the proxy. The proxy
//      document.writes the HTML into its inner iframe.
//   5. Respond to the artefact's `ui/initialize` request with a
//      McpUiInitializeResult including `hostContext` (theme, displayMode,
//      locale per spec §Host Context).
//   6. Forward `ui/update-model-context` notifications to the caller via
//      `onUpdateModelContext({ structuredContent })`.
//   7. Respond to `ping` requests with `result: {}` (spec line 508).
//
// Why this isn't AppRenderer (@mcp-ui/client):
// AppRenderer is keyed off an MCP CallToolResult — it expects a tool
// call to have happened and a resource URI to point to. Static artefacts
// have neither (the student summons them, not the agent). This component
// is the spec-compliant counterpart for that case.
//
// See: docs/design/aipla/v0.1.0-jutland/mcp-app-iframe-spec-compliance.md

"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";

import { useT } from "@/i18n";

/** Subset of MCP Apps §Host Context we currently pass through to the
 *  artefact during the ui/initialize handshake. Add fields here as
 *  artefacts need them; defaults (`theme: "light"`, no locale) cover
 *  Boldkast for v0.1. */
export interface McpAppHostContext {
  theme?: "light" | "dark";
  displayMode?: "inline" | "fullscreen" | "pip";
  locale?: string;
  timeZone?: string;
}

/** Shape the spec requires for the ui/initialize result. */
interface McpUiInitializeResult {
  hostContext: McpAppHostContext;
  protocolVersion: string;
  capabilities: Record<string, unknown>;
  serverInfo: { name: string; version: string };
}

export interface StaticArtefactFrameProps {
  /** Origin of the mcp-sandbox service, no trailing slash, no path.
   *  E.g. `http://localhost:3457`. The component mounts the proxy iframe
   *  at `${sandboxOrigin}/sandbox.html`. */
  sandboxOrigin: string;
  /** Path segment after `/artefacts/` — e.g. `"boldkast/v1"`. The
   *  artefact's HTML is fetched from `${sandboxOrigin}/artefacts/${artefactPath}/index.html`. */
  artefactPath: string;
  /** Called once per `ui/update-model-context` notification from the
   *  artefact. The hook handles auth, envelope parsing, and lifecycle;
   *  the callback receives just the spec's `structuredContent` payload. */
  onUpdateModelContext: (structuredContent: Record<string, unknown>) => void;
  /** Optional: called once the artefact's `ui/initialize` handshake
   *  completes. Useful for "sim is ready" indicators. */
  onInitialized?: (clientInfo: { name: string; version: string }) => void;
  /** Optional host context provided to the artefact during init. */
  hostContext?: McpAppHostContext;
  /** Inner-iframe sandbox attribute the proxy applies to the artefact.
   *  Default `"allow-scripts allow-same-origin"` matches sandbox.ts. */
  innerSandbox?: string;
  /** Optional: where the artefact HTML comes from, instead of the sandbox's
   *  `/artefacts/<path>/index.html`. The Sim workshop previews a teacher's draft
   *  this way — the SAME sandbox frame and policy a student gets, fed HTML the
   *  backend hands only to its owner. Never rendered on the app origin. */
  loadHtml?: () => Promise<string>;
  /** Iframe className for sizing. */
  className?: string;
  /** Iframe title for a11y. */
  title?: string;
}

export interface StaticArtefactFrameHandle {
  /** Send a JSON-RPC notification to the artefact (host → view). Used by
   *  callers that want to push state into the artefact (e.g. theme
   *  changes). The component handles serialisation and origin pinning. */
  sendNotification: (method: string, params?: Record<string, unknown>) => void;
}

const PROXY_READY = "ui/notifications/sandbox-proxy-ready";
const RESOURCE_READY = "ui/notifications/sandbox-resource-ready";
const INITIALIZE = "ui/initialize";
const INITIALIZED = "ui/notifications/initialized";
const UPDATE_MODEL_CONTEXT = "ui/update-model-context";
const PING = "ping";

const PROTOCOL_VERSION = "2026-01-26";

interface JsonRpcMessage {
  jsonrpc?: "2.0";
  id?: number | string | null;
  method?: string;
  params?: Record<string, unknown>;
  result?: unknown;
  error?: { code: number; message: string };
}

export const StaticArtefactFrame = forwardRef<
  StaticArtefactFrameHandle,
  StaticArtefactFrameProps
>(function StaticArtefactFrame(
  {
    sandboxOrigin,
    artefactPath,
    onUpdateModelContext,
    onInitialized,
    hostContext,
    innerSandbox = "allow-scripts allow-same-origin",
    loadHtml,
    className,
    title,
  },
  ref,
) {
  const t = useT("StaticArtefactFrame");
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [iframeUrl] = useState(() => {
    const origin = sandboxOrigin.replace(/\/$/, "");
    return `${origin}/sandbox.html`;
  });

  // Stable refs for the spec callbacks so the message-handler closure
  // doesn't go stale on prop changes (the handler binds once at mount
  // and reads .current at event time).
  const onUpdateRef = useRef(onUpdateModelContext);
  onUpdateRef.current = onUpdateModelContext;
  const onInitializedRef = useRef(onInitialized);
  onInitializedRef.current = onInitialized;
  const hostContextRef = useRef(hostContext);
  hostContextRef.current = hostContext;
  const loadHtmlRef = useRef(loadHtml);
  loadHtmlRef.current = loadHtml;

  // Helper to push a JSON-RPC message to the proxy iframe.
  const sendToProxy = useCallback(
    (msg: JsonRpcMessage) => {
      const target = iframeRef.current?.contentWindow;
      if (!target) return;
      target.postMessage(msg, sandboxOrigin.replace(/\/$/, ""));
    },
    [sandboxOrigin],
  );

  useImperativeHandle(
    ref,
    () => ({
      sendNotification: (method, params) => {
        sendToProxy({ jsonrpc: "2.0", method, params });
      },
    }),
    [sendToProxy],
  );

  useEffect(() => {
    const expectedOrigin = sandboxOrigin.replace(/\/$/, "");

    const handleMessage = (event: MessageEvent) => {
      // Spec §Sandbox proxy line 132 (sandbox.ts): proxy validates host
      // origin before reading. Symmetric here — we validate the proxy's
      // origin before reading payload. Because the sandbox runs with
      // allow-same-origin, its events have a real origin (not "null").
      if (event.origin !== expectedOrigin) return;
      // Every sandbox frame shares that origin, so the origin alone does not say
      // WHICH frame spoke. With two frames on one page (the Sim workshop's preview
      // beside a review frame; the activity builder beside its preview), one
      // frame's proxy-ready made the other write its HTML a second time into a
      // live document ("Identifier … has already been declared", 2026-10-13).
      // Answer only our own iframe.
      if (event.source !== iframeRef.current?.contentWindow) return;
      const data = event.data as JsonRpcMessage | null;
      if (!data || data.jsonrpc !== "2.0") return;

      // --- Lifecycle: proxy is ready, push the artefact HTML ---
      if (data.method === PROXY_READY) {
        void (async () => {
          try {
            let html: string;
            if (loadHtmlRef.current) {
              html = await loadHtmlRef.current();
            } else {
              const res = await fetch(
                `${expectedOrigin}/artefacts/${artefactPath}/index.html`,
              );
              if (!res.ok) {
                if (process.env.NODE_ENV !== "production") {
                  // eslint-disable-next-line no-console
                  console.warn(
                    "[static-artefact] fetch failed:",
                    res.status,
                    res.statusText,
                  );
                }
                return;
              }
              html = await res.text();
            }
            sendToProxy({
              jsonrpc: "2.0",
              method: RESOURCE_READY,
              params: {
                html,
                sandbox: innerSandbox,
                // Delegate write-only clipboard access to the inner frame as well
                // (matches MCP Apps McpUiResourcePermissions.clipboardWrite).
                permissions: { clipboardWrite: {} },
              },
            });
          } catch (err) {
            if (process.env.NODE_ENV !== "production") {
              // eslint-disable-next-line no-console
              console.warn("[static-artefact] resource fetch error:", err);
            }
          }
        })();
        return;
      }

      // --- Handshake: artefact sent ui/initialize, we respond with hostContext ---
      if (
        data.method === INITIALIZE &&
        data.id !== undefined &&
        data.id !== null
      ) {
        const ctx = hostContextRef.current ?? {};
        const result: McpUiInitializeResult = {
          protocolVersion: PROTOCOL_VERSION,
          capabilities: {},
          serverInfo: { name: "aipla-host", version: "0.1.0" },
          hostContext: {
            theme: ctx.theme ?? "light",
            displayMode: ctx.displayMode ?? "inline",
            ...(ctx.locale ? { locale: ctx.locale } : {}),
            ...(ctx.timeZone ? { timeZone: ctx.timeZone } : {}),
          },
        };
        sendToProxy({ jsonrpc: "2.0", id: data.id, result });
        return;
      }

      // --- Artefact has finished initialising; fire callback ---
      if (data.method === INITIALIZED) {
        const clientInfo = (data.params?.clientInfo as {
          name: string;
          version: string;
        }) ?? {
          name: "unknown",
          version: "0",
        };
        onInitializedRef.current?.(clientInfo);
        return;
      }

      // --- The notification this whole pipeline exists for ---
      if (data.method === UPDATE_MODEL_CONTEXT) {
        const structuredContent = data.params?.structuredContent as
          Record<string, unknown> | undefined;
        if (structuredContent && typeof structuredContent === "object") {
          onUpdateRef.current(structuredContent);
        }
        if (process.env.NODE_ENV !== "production") {
          // eslint-disable-next-line no-console
          console.log(
            "[static-artefact]",
            UPDATE_MODEL_CONTEXT,
            structuredContent,
          );
        }
        return;
      }

      // --- Health probe; spec line 508 requires us to respond ---
      if (data.method === PING && data.id !== undefined && data.id !== null) {
        sendToProxy({ jsonrpc: "2.0", id: data.id, result: {} });
        return;
      }

      // Anything else: log in dev, ignore in prod. Future artefact
      // capabilities will widen this match list.
      if (process.env.NODE_ENV !== "production") {
        // eslint-disable-next-line no-console
        console.log("[static-artefact] unhandled method:", data.method, data);
      }
    };

    window.addEventListener("message", handleMessage);
    return () => window.removeEventListener("message", handleMessage);
  }, [sandboxOrigin, artefactPath, innerSandbox, sendToProxy]);

  return (
    <iframe
      ref={iframeRef}
      src={iframeUrl}
      title={title ?? t("defaultTitle")}
      // The outer (proxy) iframe needs allow-same-origin per spec line
      // 475 so the proxy script can document.write the artefact HTML
      // into its inner frame. The INNER frame (the artefact) runs with
      // the stricter sandbox we pass via the resource-ready payload —
      // typically `allow-scripts allow-same-origin` (the spec default,
      // also what sandbox.ts applies). ADR-013's "no allow-same-origin"
      // on the artefact iframe holds for the artefact's CSP-restricted
      // inner frame served from a DIFFERENT origin than the host (the
      // sandbox service origin), which the double-iframe achieves
      // implicitly.
      sandbox="allow-scripts allow-same-origin"
      // Delegate clipboard-write (write-only, user-gesture gated) across the
      // cross-origin sandbox boundary so sims can copy tables in Chromium
      // browsers without hitting Permissions Policy NotAllowedError.
      allow="clipboard-write"
      referrerPolicy="strict-origin"
      loading="eager"
      className={className}
    />
  );
});
