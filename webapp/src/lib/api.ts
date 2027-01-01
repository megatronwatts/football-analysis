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
  /** `data` holds the structured part of an error such as { code: "odds_changed", odds: 1.9 }. */
  constructor(message: string, readonly status: number, readonly data: Record<string, unknown> = {}) {
    super(message);
  }
  get code(): string { return typeof this.data.code === "string" ? this.data.code : ""; }
}

export function saveEmail(email: string) {
  for (const store of [localStorage, sessionStorage]) if (store.getItem(EMAIL) !== null) store.setItem(EMAIL, email);
}

/** After "log out everywhere" or a password change the server hands back a fresh token for this device. */
export function replaceToken(token: string) {
  const store = localStorage.getItem(TOKEN) !== null ? localStorage : sessionStorage;
  store.setItem(TOKEN, token);
}

export async function api<T>(path: string, init: { method?: string; body?: unknown; key?: string } = {}): Promise<T> {
  const token = getToken();
  let res: Response;
  try {
    res = await fetch(path, {
      method: init.method ?? "GET",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init.key ? { "Idempotency-Key": init.key } : {}),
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
    const d = body?.detail;
    const text = typeof d === "string" ? d : d && typeof d.message === "string" ? d.message : "";
    throw new ApiError(text || "The server is not answering. Try again in a moment.", res.status,
      d && typeof d === "object" ? d : {});
  }
  return body as T;
}
