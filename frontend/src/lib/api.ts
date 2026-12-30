// Typed calls to the server.
export class ApiError extends Error {
  code: string;
  constructor(code: string, message: string) { super(message); this.code = code; }
}

export async function call<T = Record<string, never>>(method: string, url: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${url}`, {
      method, credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("offline", "The server can't be reached. Check your connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data?.ok) {
    const error = new ApiError(data?.error?.code ?? "server_error", data?.error?.message ?? "Something went wrong. Try again in a moment.");
    if (error.code === "login_required") window.dispatchEvent(new Event("logged-out"));
    throw error;
  }
  return data as T;
}
export const get = <T,>(url: string) => call<T>("GET", url);
export const post = <T = Record<string, never>,>(url: string, body: unknown = {}) => call<T>("POST", url, body);

export type Plan = {
  id: "free" | "pro" | "premium"; name: string; price_inr: number; monthly_characters: number; max_characters: number;
  monthly_generations: number | null; history_limit: number | null; downloads: boolean; all_voices: boolean; premium_controls: boolean; priority: number; position: number;
};
export type Usage = {
  plan: Plan; used: number; limit: number; remaining: number; generations_left: number | null; period_end: string; renews: boolean; payment_problem: boolean;
};
export type User = { id: string; email: string; name: string; role: "user" | "admin"; created_at: string };
export type Controls = { speed: { min: number; max: number; default: number }; stability: boolean; similarity: boolean; style: boolean; style_supported: boolean };
export type Setup = { accounts: boolean; voice: boolean; payments: boolean };
export type Session = {
  brand: string; support_email: string | null; setup: Setup; user: User | null; usage: Usage | null; controls: Controls | null; missing?: Record<keyof Setup, string[]>;
};
export type Voice = { id: string; name: string; tagline: string; style: string; suited_for: string[]; on_free_plan: boolean; ready: boolean };
export type VoiceSettings = { speed: number; stability: number; similarity: number; style: number };
export type Generation = {
  id: string; status: "queued" | "processing" | "done" | "failed"; progress: number; error: string | null; voice: string; voice_name: string; text: string;
  characters: number; settings: { speed: number; stability: number; similarity_boost: number; style?: number }; duration: number | null; bytes: number | null; created_at: string;
};
export type Payment = { id: string; plan_id: string | null; amount_paise: number; currency: string; status: string; method: string | null; created_at: string };
export type Billing = Usage & { payments_ready: boolean; planned: { plan: string; starts_at: string | null } | null; payments: Payment[] };
