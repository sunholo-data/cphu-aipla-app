import { createHmac, randomUUID } from "node:crypto";
import type { Mail } from "@/lib/oidc/realmClient";

export interface RenderedMail {
  subject: string;
  text: string;
  toEmail: string;
  toName?: string;
}

export interface ScalewayAdditionalHeader {
  key: string;
  value: string;
}

export interface SunholoMailHeaderInput {
  realm: string;
  env: string;
  event: string;
  deliveryId: string;
  to: string;
  replyTo?: string;
  signingSecret?: string;
}

export interface ScalewayTemConfig {
  apiKey: string;
  projectId: string;
  region: string;
  fromEmail: string;
  fromName: string;
  replyTo: string;
  realm: string;
  env: string;
  headerSigningSecret?: string;
}

/**
 * Compute the 64-character lowercase hex HMAC-SHA256 signature for Sunholo
 * outbound mail headers. Byte-for-byte compatible with
 * `sunholo-data/auth-server/src/mail-headers.ts`.
 */
export function signMailHeaders(
  secret: string,
  meta: Pick<SunholoMailHeaderInput, "realm" | "env" | "event" | "deliveryId" | "to">,
): string {
  const canonical = `${meta.realm}.${meta.env}.${meta.event}.${meta.deliveryId}.${meta.to.trim().toLowerCase()}`;
  return createHmac("sha256", secret).update(canonical).digest("hex");
}

export function buildSunholoMailHeaders(input: SunholoMailHeaderInput): Record<string, string> {
  const headers: Record<string, string> = {
    "Auto-Submitted": "auto-generated",
    "List-Id": `<auth.${input.realm}.sunholo.com>`,
    "X-Entity-Ref-ID": `<${input.deliveryId}>`,
    "X-Sunholo-Realm": input.realm,
    "X-Sunholo-Env": input.env,
    "X-Sunholo-Event": input.event,
    "X-Sunholo-Delivery-Id": input.deliveryId,
  };
  if (input.replyTo && input.replyTo.trim().length > 0) {
    headers["Reply-To"] = input.replyTo.trim();
  }
  if (input.signingSecret && input.signingSecret.length > 0) {
    headers["X-Sunholo-Sig"] = signMailHeaders(input.signingSecret, input);
  }
  return headers;
}

export function toScalewayAdditionalHeaders(
  input: SunholoMailHeaderInput,
): ScalewayAdditionalHeader[] {
  return Object.entries(buildSunholoMailHeaders(input)).map(([key, value]) => ({ key, value }));
}

export function getScalewayTemConfig(): ScalewayTemConfig | null {
  const apiKey = process.env.MAIL_API_KEY?.trim();
  const projectId = process.env.SCW_TEM_PROJECT_ID?.trim();
  if (!apiKey || !projectId) return null;
  return {
    apiKey,
    projectId,
    region: process.env.SCW_TEM_REGION?.trim() || "fr-par",
    fromEmail: process.env.MAIL_FROM_EMAIL?.trim() || "aipla@mail.sunholo.com",
    fromName: process.env.MAIL_FROM_NAME?.trim() || "AIPLA",
    replyTo: process.env.MAIL_REPLY_TO?.trim() || "mark.edmondson@ind.ku.dk",
    realm: process.env.MAIL_REALM?.trim() || "aipla",
    env: process.env.MAIL_ENV?.trim() || "dev",
    headerSigningSecret: process.env.MAIL_HEADER_SIGNING_SECRET?.trim() || undefined,
  };
}

export function renderOidcMail(mail: Mail): RenderedMail {
  if (mail.template === "invite") {
    const isEn = mail.locale.toLowerCase().startsWith("en");
    const greeting = mail.name
      ? isEn
        ? `Hi ${mail.name},`
        : `Hej ${mail.name},`
      : isEn
        ? "Hi,"
        : "Hej,";
    if (isEn) {
      return {
        toEmail: mail.to,
        toName: mail.name,
        subject: "You have been invited to AIPLA",
        text: [
          greeting,
          "",
          "You have been invited to sign in to AIPLA.",
          "Open the link below to activate your account:",
          "",
          mail.link,
          "",
          `This link expires at ${mail.expiresAt}.`,
        ].join("\n"),
      };
    }
    return {
      toEmail: mail.to,
      toName: mail.name,
      subject: "Du er inviteret til AIPLA",
      text: [
        greeting,
        "",
        "Du er blevet inviteret til at logge ind på AIPLA.",
        "Åbn linket herunder for at aktivere din konto:",
        "",
        mail.link,
        "",
        `Linket udløber ${mail.expiresAt}.`,
      ].join("\n"),
    };
  }

  if (mail.template === "password-reset") {
    return {
      toEmail: mail.to,
      subject: "Nulstil din adgangskode til AIPLA",
      text: [
        "Hej,",
        "",
        "Brug linket herunder for at vælge en ny adgangskode til AIPLA:",
        "",
        mail.link,
        "",
        `Linket udløber ${mail.expiresAt}. Hvis du ikke har bedt om dette, kan du se bort fra mailen.`,
      ].join("\n"),
    };
  }

  // sign-in-link
  return {
    toEmail: mail.to,
    subject: "Dit login-link til AIPLA",
    text: [
      "Hej,",
      "",
      "Åbn linket herunder for at logge ind på AIPLA:",
      "",
      mail.link,
      "",
      `Linket udløber ${mail.expiresAt}.`,
    ].join("\n"),
  };
}

export async function sendViaScalewayTem(
  mail: Mail,
  cfg: ScalewayTemConfig,
  doFetch: typeof fetch = fetch,
  deliveryId?: string,
): Promise<{ emailId: string }> {
  const rendered = renderOidcMail(mail);
  const resolvedDeliveryId =
    deliveryId || (mail.template === "invite" ? mail.inviteId : randomUUID());
  const additionalHeaders = toScalewayAdditionalHeaders({
    realm: cfg.realm,
    env: cfg.env,
    event: mail.template,
    deliveryId: resolvedDeliveryId,
    to: rendered.toEmail,
    replyTo: cfg.replyTo,
    signingSecret: cfg.headerSigningSecret,
  });

  const url = `https://api.scaleway.com/transactional-email/v1alpha1/regions/${encodeURIComponent(cfg.region)}/emails`;
  const res = await doFetch(url, {
    method: "POST",
    headers: {
      "X-Auth-Token": cfg.apiKey,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      project_id: cfg.projectId,
      from: { email: cfg.fromEmail, name: cfg.fromName },
      to: [{ email: rendered.toEmail, ...(rendered.toName ? { name: rendered.toName } : {}) }],
      subject: rendered.subject,
      text: rendered.text,
      additional_headers: additionalHeaders,
    }),
  });

  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(`Scaleway TEM answered ${res.status}: ${detail.slice(0, 200)}`);
  }

  const body = (await res.json().catch(() => ({}))) as { emails?: Array<{ id?: string }> };
  const emailId = body.emails?.[0]?.id ?? "sent";
  return { emailId };
}
