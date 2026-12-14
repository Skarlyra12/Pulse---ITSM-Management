/**
 * Same-origin proxy from the browser to the Pulse API (ADR-0016).
 *
 * Only `/api/v1/*` is forwarded. Request and response bodies are streamed, never
 * buffered, so large uploads pass through without filling memory. A short list of
 * headers is forwarded, and cookies never are. Every call carries an `X-Request-ID`, so
 * web and API logs can be correlated.
 */
import type { NextRequest } from "next/server";

import { apiUrl, newRequestId } from "@/lib/api";

const REQUEST_HEADERS = ["accept", "content-type", "content-length"];
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const RESPONSE_HEADERS = ["content-type", "location", "x-request-id", "allow"];
const TRUSTED_REQUEST_ID = /^[A-Za-z0-9._-]{1,128}$/;

type Context = { params: Promise<{ path: string[] }> };

function problem(status: number, title: string, detail: string): Response {
  return Response.json(
    { type: "about:blank", title, status, detail },
    { status, headers: { "content-type": "application/problem+json" } },
  );
}

async function proxy(request: NextRequest, context: Context): Promise<Response> {
  const { path } = await context.params;
  // "." and "..", or separators hidden inside a decoded segment, could leave /api/v1.
  if (path.some((segment) => segment === "." || segment === ".." || /[/\\]/.test(segment))) {
    return problem(400, "Bad Request", "This path is not allowed.");
  }
  // Without accounts, a page on another site could otherwise make a visitor's browser
  // post uploads through this proxy (the API never sees the browser's Origin).
  const origin = request.headers.get("origin");
  if (!SAFE_METHODS.has(request.method) && origin) {
    let sameOrigin = false;
    try {
      sameOrigin = new URL(origin).host === request.headers.get("host");
    } catch {
      sameOrigin = false;
    }
    if (!sameOrigin) {
      return problem(403, "Cross-origin request refused", "Changes are accepted only from Pulse itself.");
    }
  }
  const target = new URL(`/api/v1/${path.map(encodeURIComponent).join("/")}`, apiUrl());
  target.search = request.nextUrl.search;

  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const incomingId = request.headers.get("x-request-id");
  headers.set(
    "x-request-id",
    incomingId && TRUSTED_REQUEST_ID.test(incomingId) ? incomingId : newRequestId(),
  );

  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    redirect: "manual",
    cache: "no-store",
  };
  if (request.method !== "GET" && request.method !== "HEAD" && request.body) {
    init.body = request.body;
    init.duplex = "half";
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, init);
  } catch (error) {
    console.error("pulse-api proxy request failed", {
      requestId: headers.get("x-request-id"),
      error,
    });
    return problem(502, "Bad Gateway", "The Pulse API could not be reached.");
  }
  const responseHeaders = new Headers();
  for (const name of RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  // Never reveal the API's internal address: keep only the path of an absolute Location.
  const location = responseHeaders.get("location");
  if (location && /^https?:\/\//.test(location)) {
    const parsed = new URL(location);
    responseHeaders.set("location", `${parsed.pathname}${parsed.search}`);
  }
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export const dynamic = "force-dynamic";
export { proxy as DELETE, proxy as GET, proxy as POST };
