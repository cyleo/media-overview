export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL !== undefined
    ? process.env.NEXT_PUBLIC_API_URL
    : "";


/** FastAPI 422 `detail` is a list of {loc, msg}; show it as "field: message" lines. */
function formatDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return JSON.stringify(detail);
  return detail
    .map((d) => {
      if (!d || typeof d !== "object" || typeof d.msg !== "string") return JSON.stringify(d);
      const loc = Array.isArray(d.loc) ? d.loc.filter((p: unknown) => p !== "body").join(".") : "";
      return loc ? `${loc}: ${d.msg}` : d.msg;
    })
    .join("\n");
}

export async function fetchApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
  // A FormData body (photo upload) must set its own multipart boundary.
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(url, { ...options, headers });

  if (!response.ok) {
    let errorMessage = `API Error: ${response.status} ${response.statusText}`;
    try {
      const errorJson = await response.json();
      if (errorJson.detail) {
        errorMessage = formatDetail(errorJson.detail);
      }
    } catch {
      // Keep default error message
    }
    throw new Error(errorMessage);
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** Message of anything thrown (fetchApi throws Error; others may throw strings). */
export const errorMessage = (err: unknown) => (err instanceof Error ? err.message : String(err));
