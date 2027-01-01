// Client for the admin panel API (/api/admin/...). Separate from the bettor login: its own token, kept only for this
// browser tab (sessionStorage), so closing the tab signs the admin out. The server also ends sessions on its own
// (8 hours, or 60 minutes without use) and can revoke them from Settings -> Security.
const KEY = "fb_admin_token";

export const adminToken = (): string | null => (typeof window === "undefined" ? null : sessionStorage.getItem(KEY));
export const saveAdminToken = (t: string) => sessionStorage.setItem(KEY, t);
export const clearAdminToken = () => sessionStorage.removeItem(KEY);

export class AdminApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

/** Saves a file that only admins may open (a plain link cannot carry the sign-in). */
export async function adminDownload(path: string, name: string) {
  const res = await fetch(path, { headers: { Authorization: `Bearer ${adminToken() ?? ""}` } });
  if (!res.ok) throw new AdminApiError("The file could not be downloaded.", res.status);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export async function aapi<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const token = adminToken();
  let res: Response;
  try {
    res = await fetch(path, {
      method: init.method ?? "GET",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new AdminApiError("Cannot reach the server.", 0);
  }
  const body = await res.json().catch(() => null);
  if (res.status === 401 && token && !path.startsWith("/api/admin/auth/")) {
    clearAdminToken();
    window.location.assign("/admin/login?expired=1");
  }
  if (!res.ok || body === null) {
    const d = body?.detail;
    const text = typeof d === "string" ? d : d && typeof d.message === "string" ? d.message : "";
    throw new AdminApiError(text || "The server is not answering. Try again in a moment.", res.status);
  }
  return body as T;
}

// ---- formatting --------------------------------------------------------------------------------------------------------
/** Kobo (integer) -> "₦1,250.50". */
export const naira = (kobo: number) => {
  const v = kobo / 100;
  return "₦" + v.toLocaleString("en-NG", { minimumFractionDigits: Number.isInteger(v) ? 0 : 2, maximumFractionDigits: 2 });
};
/** Compact: ₦48.2M, ₦12.5K. */
export const nairaShort = (kobo: number) => {
  const v = kobo / 100;
  if (v >= 1e9) return `₦${(v / 1e9).toFixed(1).replace(/\.0$/, "")}B`;
  if (v >= 1e6) return `₦${(v / 1e6).toFixed(1).replace(/\.0$/, "")}M`;
  if (v >= 1e4) return `₦${(v / 1e3).toFixed(1).replace(/\.0$/, "")}K`;
  return naira(kobo);
};
export const coinsShort = (n: number) =>
  n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, "")}M` : n >= 1e3 ? `${(n / 1e3).toFixed(1).replace(/\.0$/, "")}K` : String(n);
/** A bet stake or payout: kobo for NGN, whole coins for PLAY. */
export const amountOf = (n: number, currency: string) => (currency === "NGN" ? naira(n) : `${n.toLocaleString("en-US")} coins`);

export function ago(seconds?: number | null): string {
  if (!seconds) return "never";
  const s = Math.max(0, Math.round(Date.now() / 1000 - seconds));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min${s < 120 ? "" : "s"} ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} hr${s < 7200 ? "" : "s"} ago`;
  const d = Math.floor(s / 86400);
  return d < 30 ? `${d} day${d === 1 ? "" : "s"} ago` : new Date(seconds * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
export const dateOf = (seconds?: number | null) =>
  seconds ? new Date(seconds * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "–";
export const dateTimeOf = (seconds?: number | null) =>
  seconds ? new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "–";
