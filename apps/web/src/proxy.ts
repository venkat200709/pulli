import { type NextRequest, NextResponse } from "next/server";

const api = process.env.PULLI_API_URL ?? "http://127.0.0.1:8000";
const developing = process.env.NODE_ENV === "development";
const nameOf = (host: string) => host.replace(/:\d+$/, "").toLowerCase();
const known = new Set(["localhost", "127.0.0.1", "[::1]", nameOf(publicHost())]);

function publicHost() {
  return URL.parse(process.env.PULLI_PUBLIC_URL ?? "")?.host ?? "localhost";
}

function answersTo(host: string) {
  const name = nameOf(host);
  return known.has(name) || !/[.:]/.test(name);
}

function policy(nonce: string) {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${developing ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "worker-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const host = request.headers.get("host") ?? "";
  if (!answersTo(host)) return new NextResponse("Pulli does not answer under this name.", { status: 421 });
  const headers = new Headers(request.headers);
  headers.set("x-forwarded-host", host);
  if (pathname.startsWith("/api/"))
    return NextResponse.rewrite(new URL(pathname + search, api), { request: { headers } });
  const nonce = crypto.randomUUID().replaceAll("-", "");
  headers.set("x-nonce", nonce);
  headers.set("x-path", pathname + search);
  headers.set("content-security-policy", policy(nonce));
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy(nonce));
  response.headers.set("Cross-Origin-Opener-Policy", "same-origin");
  response.headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
  response.headers.set("Referrer-Policy", "same-origin");
  response.headers.set("X-Content-Type-Options", "nosniff");
  return response;
}

export const config = { matcher: ["/((?!_next/static|_next/image|icon.svg).*)"] };
