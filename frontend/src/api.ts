import type { AnalysisResult, DaySummary, Goals, Health, History, Meal, MealPayload, UsdaFood } from "./types";

const API_URL = (process.env.API_URL || "").replace(/\/$/, "");
const VISITOR_KEY = "food-journal.visitor-id";
const DEMO_KEY = "food-journal.demo-code";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** For 429 errors: which daily limit was reached ("visitor", "ip" or "global"). */
    readonly scope?: string,
  ) {
    super(message);
  }
}

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

let memoryVisitorId: string | null = null;

/** Anonymous identifier that keeps this browser's journal separate (no account). */
export function visitorId(): string {
  const store = storage();
  const saved = store?.getItem(VISITOR_KEY) ?? memoryVisitorId;
  if (saved) return saved;
  const created =
    typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
          (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16),
        );
  memoryVisitorId = created;
  store?.setItem(VISITOR_KEY, created);
  return created;
}

export function getDemoCode(): string {
  return storage()?.getItem(DEMO_KEY) ?? "";
}

export function setDemoCode(code: string): void {
  const store = storage();
  if (!store) return;
  if (code) store.setItem(DEMO_KEY, code);
  else store.removeItem(DEMO_KEY);
}

/** Absolute URL for a path returned by the API (e.g. a meal photo). */
export function apiUrl(path: string): string {
  return path.startsWith("http") ? path : API_URL + path;
}

const STATUS_MESSAGES: Record<number, string> = {
  429: "Trop de requêtes pour le moment. Réessayez plus tard.",
  500: "Erreur du serveur. Réessayez.",
  502: "Un service externe ne répond pas. Réessayez.",
  503: "Service temporairement indisponible.",
};

// Generous default: a free-tier server can take up to a minute to wake up.
async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 90_000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  const headers = new Headers(init.headers);
  headers.set("X-Visitor-Id", visitorId());
  const demo = getDemoCode();
  if (demo) headers.set("X-Demo-Code", demo);
  let response: Response;
  try {
    response = await fetch(apiUrl(path), { ...init, headers, signal: controller.signal });
  } catch (error) {
    if ((error as Error).name === "AbortError") {
      throw new ApiError("Le serveur met trop de temps à répondre. Réessayez.", 0);
    }
    throw new ApiError("Impossible de joindre le serveur. Vérifiez votre connexion.", 0);
  } finally {
    window.clearTimeout(timer);
  }
  if (response.status === 204) return undefined as T;
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const data = body as { error?: string; scope?: string } | null;
    throw new ApiError(
      data?.error || STATUS_MESSAGES[response.status] || `Erreur ${response.status}`,
      response.status,
      data?.scope,
    );
  }
  return body as T;
}

function json(method: string, data: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

export const api = {
  health: () => request<Health>("/api/health", {}, 90_000),
  usage: () => request<{ remaining_analyses: number | null; limit_per_day: number; demo: boolean }>("/api/usage"),
  analyze: (image: Blob) =>
    request<AnalysisResult>("/api/analyze", { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: image }, 120_000),
  searchFoods: (query: string) =>
    request<{ foods: UsdaFood[] }>(`/api/foods/search?q=${encodeURIComponent(query)}`).then((r) => r.foods),
  summary: (date: string) => request<DaySummary>(`/api/summary?date=${date}`),
  history: (date: string, days = 7) => request<History>(`/api/history?date=${date}&days=${days}`),
  getMeal: (id: string) => request<Meal>(`/api/meals/${id}`),
  createMeal: (payload: MealPayload) => request<Meal>("/api/meals", json("POST", payload)),
  updateMeal: (id: string, payload: MealPayload) => request<Meal>(`/api/meals/${id}`, json("PUT", payload)),
  deleteMeal: (id: string) => request<void>(`/api/meals/${id}`, { method: "DELETE" }),
  getGoals: () => request<Goals>("/api/goals"),
  setGoals: (goals: Goals) => request<Goals>("/api/goals", json("PUT", goals)),
};
