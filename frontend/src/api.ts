export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    const msg =
      typeof detail === "string"
        ? detail
        : detail && typeof detail === "object" && "message" in detail
          ? String((detail as { message: string }).message)
          : `Request failed (${status})`;
    super(msg);
    this.status = status;
    this.detail = detail;
  }
  get problems(): string[] {
    const d = this.detail as { problems?: string[] } | undefined;
    return d?.problems ?? [];
  }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  const r = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body !== undefined && !isForm ? { "Content-Type": "application/json" } : undefined,
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });
  if (r.status === 401 && !path.endsWith("/auth/login")) {
    window.dispatchEvent(new Event("auth:expired"));
  }
  const text = await r.text();
  const data = text ? JSON.parse(text) : null;
  if (!r.ok) throw new ApiError(r.status, data?.detail ?? data);
  return data as T;
}

export const api = {
  get: <T>(p: string) => req<T>("GET", p),
  post: <T>(p: string, body?: unknown) => req<T>("POST", p, body ?? {}),
  patch: <T>(p: string, body: unknown) => req<T>("PATCH", p, body),
  put: <T>(p: string, body: unknown) => req<T>("PUT", p, body),
  del: <T>(p: string) => req<T>("DELETE", p),
  upload: <T>(p: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return req<T>("POST", p, fd);
  },
};
