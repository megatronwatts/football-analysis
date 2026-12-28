// The codes of a scanned label, kept in this tab while the person signs in or makes an account.
const KEY = "fb_label";
export interface Label { id: string; code: string }

export const keepLabel = (l: Label) => sessionStorage.setItem(KEY, JSON.stringify(l));
export const hasLabel = () => sessionStorage.getItem(KEY) !== null;
export function takeLabel(): Label | null {
  try { return JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Label | null; } catch { return null; } finally { sessionStorage.removeItem(KEY); }
}
