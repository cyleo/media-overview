import { NextRequest, NextResponse } from "next/server";

// Optional built-in password (HTTP Basic), off unless APP_PASSWORD is set; the backend checks
// the same credentials on /api. Behind an auth proxy (Authelia, oauth2-proxy) leave it unset.
// Constant-time compare of SHA-256 digests (equal length, no early exit).
async function safeEqual(a: string, b: string) {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([a, b].map(async (v) => new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(v)))));
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

export async function proxy(request: NextRequest) {
  const password = process.env.APP_PASSWORD;
  if (!password) return NextResponse.next();
  // Buffer, not btoa: browsers send the credentials as UTF-8 and btoa only knows Latin-1.
  const expected = "Basic " + Buffer.from(`${process.env.APP_USER || "admin"}:${password}`).toString("base64");
  if (await safeEqual(request.headers.get("authorization") ?? "", expected)) return NextResponse.next();
  return new NextResponse("Authentication required", {
    status: 401,
    headers: { "WWW-Authenticate": 'Basic realm="Media Overview"' },
  });
}

export const config = {
  // Static build files and the PWA manifest/icons stay public: browsers fetch the manifest without credentials.
  matcher: ["/((?!_next/static|favicon.ico|logo.svg|icon-192.png|icon-512.png|manifest.json|api/sync/webhook).*)"],
};
