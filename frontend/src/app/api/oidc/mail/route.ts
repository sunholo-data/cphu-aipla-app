import { NextResponse, type NextRequest } from "next/server";
import { getHookSecret } from "@/lib/oidc/config";
import { verifyAndParseHook, type Mail } from "@/lib/oidc/realmClient";
import { getOidcStore } from "@/lib/oidc/store";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(req: NextRequest): Promise<NextResponse> {
  const secret = getHookSecret();
  if (!secret) {
    return NextResponse.json(
      { error: "oidc_hook_not_configured" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  const rawBody = await req.text();
  const store = getOidcStore();
  const mail = await verifyAndParseHook<Mail>(
    secret,
    req.headers,
    rawBody,
    (sig, expiresAt) => store.claimHookReplay(sig, expiresAt),
  );

  if (!mail) {
    return new NextResponse(null, {
      status: 401,
      headers: { "Cache-Control": "no-store" },
    });
  }

  if (
    typeof mail.template !== "string" ||
    typeof mail.to !== "string" ||
    typeof mail.link !== "string"
  ) {
    return NextResponse.json(
      { code: "INVALID_MAIL_PAYLOAD" },
      { status: 422, headers: { "Cache-Control": "no-store" } },
    );
  }

  // Dev mode (and pre-TEM): store delivered links in Firestore `oidc_dev_mail_outbox`
  // so magic-link, password reset, and invite flows can be tested end-to-end.
  // Test/prod transactional email (Scaleway TEM via MAIL_API_KEY) will plug in here.
  const id = await store.writeDevMailOutbox(mail);
  return NextResponse.json(
    { ok: true, id, mode: "dev-outbox" },
    { status: 200, headers: { "Cache-Control": "no-store" } },
  );
}
