/**
 * Browser-side calls, through the same-origin proxy at /api/v1 (ADR-0016).
 * Errors arrive as RFC 9457 problem documents and become `ApiProblem`s.
 */

export class ApiProblem extends Error {
  constructor(
    readonly status: number,
    readonly title: string,
    readonly detail: string | undefined,
    readonly type: string,
    readonly requestId: string | undefined,
  ) {
    super(detail ? `${title}: ${detail}` : title);
  }
}

async function toProblem(response: Response): Promise<ApiProblem> {
  let body: Record<string, unknown> = {};
  try {
    body = (await response.json()) as Record<string, unknown>;
  } catch {
    // not JSON: keep the status line only
  }
  return new ApiProblem(
    response.status,
    typeof body.title === "string" ? body.title : response.statusText || "Request failed",
    typeof body.detail === "string" ? body.detail : undefined,
    typeof body.type === "string" ? body.type : "about:blank",
    response.headers.get("x-request-id") ?? undefined,
  );
}

export async function callApi<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { accept: "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!response.ok) throw await toProblem(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
