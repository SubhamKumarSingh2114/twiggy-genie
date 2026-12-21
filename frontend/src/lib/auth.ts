const TOKEN_KEY = "twiggy_genie_jwt";
const CONV_KEY = "twiggy_genie_conv_id";
export const AUTH_CHANGE_EVENT = "twiggy-auth-change";

/**
 * Browser sessionStorage is used for JWT persistence across page reloads within
 * the same tab without leaking to other tabs or persisting indefinitely like
 * localStorage. Limitation: sessionStorage is still accessible to same-origin JS
 * (mitigated by strict CSP/XSS hygiene); production deployments with a shared
 * domain can upgrade to HttpOnly SameSite=Lax cookies.
 */
export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(TOKEN_KEY, token);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export function clearAuthToken(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(CONV_KEY);
  window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export function getSavedConversationId(): number | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(CONV_KEY);
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

export function setSavedConversationId(id: number | null): void {
  if (typeof window === "undefined") return;
  if (id === null) {
    window.sessionStorage.removeItem(CONV_KEY);
  } else {
    window.sessionStorage.setItem(CONV_KEY, String(id));
  }
}
