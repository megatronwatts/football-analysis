const TOKEN = "fb_token";
const EMAIL = "fb_email";

/** "Remember me" keeps the session in localStorage; otherwise it ends with the tab. */
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem(TOKEN) ?? localStorage.getItem(TOKEN);
}
export function getEmail(): string {
  return sessionStorage.getItem(EMAIL) ?? localStorage.getItem(EMAIL) ?? "";
}
export function saveSession(token: string, email: string, remember: boolean) {
  clearSession();
  const store = remember ? localStorage : sessionStorage;
  store.setItem(TOKEN, token);
  store.setItem(EMAIL, email);
}
export function clearSession() {
  for (const store of [localStorage, sessionStorage]) {
    store.removeItem(TOKEN);
    store.removeItem(EMAIL);
  }
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const token = getToken();
  let res: Response;
  try {
    res = await fetch(path, {
      method: init.method ?? "GET",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError("Cannot reach the server.", 0);
  }
  if (res.status === 401 && token && !/^\/api\/(login|signup)/.test(path)) {
    clearSession();
    window.location.assign("/login?expired=1");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok || body === null) {
    const detail = body && typeof body.detail === "string" ? body.detail : "";
    throw new ApiError(detail || "The server is not answering. Try again in a moment.", res.status);
  }
  return body as T;
}
