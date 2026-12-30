import { get, post, type Billing } from "./api";

type Details = { key: string; subscription_id: string; plan: string; price_inr: number; starts_at: string | null };
type Result = { razorpay_payment_id: string; razorpay_subscription_id: string; razorpay_signature: string };
declare global { interface Window { Razorpay?: new (options: object) => { open(): void; on(event: string, fn: (r: { error?: { description?: string } }) => void): void } } }

function loadRazorpay() {
  if (window.Razorpay) return Promise.resolve();
  return new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => resolve();
    script.onerror = () => { script.remove(); reject(new Error("The payment window could not be loaded. Turn off ad blockers for this page and try again.")); };
    document.head.append(script);
  });
}

/** Opens Razorpay's own window. Resolves to null when it was closed, otherwise once the server has checked the payment. */
export async function buy(plan: string, brand: string): Promise<string | null> {
  const [{ checkout, email, name }] = await Promise.all([post<{ checkout: Details; email: string; name: string }>("/billing/checkout", { plan }), loadRazorpay()]);
  const result = await new Promise<Result | null>((resolve) => {
    new window.Razorpay!({
      key: checkout.key, subscription_id: checkout.subscription_id, name: brand, description: `${checkout.plan}, monthly`,
      prefill: { email, name }, theme: { color: "#7C5CFC" }, handler: resolve, modal: { ondismiss: () => resolve(null) },
    }).open();
  });
  if (!result) return null;
  let { status } = await post<{ status: string }>("/billing/confirm", result);
  // Razorpay sometimes needs a moment between the payment and the start of the plan.
  for (let i = 0; i < 20 && (status === "created" || (status === "authenticated" && !checkout.starts_at)); i++) {
    await new Promise((r) => setTimeout(r, 3000));
    const now = await get<Billing>("/billing?check=1").catch(() => null);
    if (now?.plan.id === plan) status = "active";
  }
  return status;
}
