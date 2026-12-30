import { useState } from "react";
import { get, post, type Billing as Data, type Plan } from "../lib/api";
import { buy } from "../lib/checkout";
import { day, rupees } from "../lib/format";
import { useSession, useTitle } from "../lib/session";
import { ask, toast } from "../studio/util.js";
import { Meter, NotSetUp, Problem, useAction, useLoad } from "../ui/parts";
import { PlanFacts } from "../ui/PlanFacts";

const STATUS: Record<string, string> = { captured: "Paid", authorized: "Being processed", refunded: "Refunded", failed: "Failed", created: "Not finished" };

export default function Billing() {
  useTitle("Plan");
  const { session, refresh } = useSession(), [buying, setBuying] = useState("");
  const billing = useLoad(() => get<Data>("/billing"), "billing"), plans = useLoad(() => get<{ plans: Plan[] }>("/plans").then((d) => d.plans), "plans");
  const now = billing.data;

  const change = useAction(async (plan: Plan) => {
    if (!now) return;
    const cheaper = now.plan.price_inr > 0 && plan.position <= now.plan.position, upgrade = now.plan.price_inr > 0 && !cheaper;
    if (cheaper || upgrade) {
      const sure = await ask(cheaper ? `Switch to ${plan.name}?` : `Upgrade to ${plan.name}?`,
        cheaper ? `${now.plan.name} stays until ${day(now.period_end)}. ${plan.name} for ${rupees(plan.price_inr * 100)} a month starts after that. Razorpay may charge a small amount now to approve the payment method, and returns it.`
          : `You pay ${rupees(plan.price_inr * 100)} now, and a new month with the full allowance starts today. ${now.plan.name} ends at once. The rest of its month is not paid back.`,
        [{ label: "Not now", value: false }, { label: "Continue to payment", value: true, kind: "primary" }]);
      if (!sure) return;
    }
    setBuying(plan.id);
    try {
      const status = await buy(plan.id, session.brand);
      if (status === "active") toast(`${plan.name} is active`);
      else if (status === "authenticated") toast(cheaper ? `${plan.name} starts on ${day(now.period_end)}` : "Your payment is being confirmed. This can take a few minutes.");
      else if (status) toast("Your payment is being confirmed. This can take a few minutes.");
    } finally { setBuying(""); billing.reload(); await refresh(); }
  });
  const cancel = useAction(async () => {
    if (!now) return;
    const sure = await ask(now.planned ? "Cancel all future payments?" : `Cancel ${now.plan.name}?`, `You keep ${now.plan.name} until ${day(now.period_end)}. After that you're on the free plan and nothing more is charged.`,
      [{ label: "Keep my plan", value: false }, { label: "Cancel plan", value: true, kind: "danger" }]);
    if (!sure) return;
    await post("/billing/cancel"); toast("Cancelled. No more payments will be made."); billing.reload(); await refresh();
  });

  return (
    <main className="mx-auto grid max-w-[1100px] gap-10 px-5 py-8 md:px-10 md:py-10">
      <h1>Your plan</h1>
      {(billing.error || plans.error) && <Problem>{billing.error || plans.error}</Problem>}
      {now && (
        <section className="card grid gap-6 md:grid-cols-[1fr_1fr_auto] md:items-center">
          <div><p className="text-2xl font-medium">{now.plan.name}</p>
            <p className="text-muted">{now.planned?.starts_at ? `Changes to ${now.planned.plan} on ${day(now.planned.starts_at)}` : now.planned ? `${now.planned.plan} is being confirmed` : now.plan.price_inr === 0 ? `New characters on ${day(now.period_end)}` : now.renews ? `Renews on ${day(now.period_end)}` : `Ends on ${day(now.period_end)}`}</p></div>
          <Meter usage={now} />
          {(now.renews || now.planned) && <button className="btn" onClick={() => cancel.run()} disabled={cancel.busy}>Cancel plan</button>}
        </section>
      )}
      {now?.payment_problem && <Problem>Your last payment didn't go through. Razorpay will try again. Check your payment method in the email from Razorpay, or choose your plan again when this one has ended.</Problem>}
      {(change.error || cancel.error) && <Problem>{change.error || cancel.error}</Problem>}
      {now && !now.payments_ready && <NotSetUp part="payments" title="Payments aren't set up yet" />}

      <section aria-label="Plans" className="grid gap-px overflow-hidden rounded-2xl border border-line bg-line md:grid-cols-3">
        {plans.data?.map((p) => {
          const mine = now?.plan.id === p.id, stopped = mine && !now!.renews && !now!.planned && p.price_inr > 0;
          return (
            <div key={p.id} className="flex flex-col gap-6 bg-panel p-6 md:p-7">
              <div><h2>{p.name}</h2><p className="mt-2"><span className="num text-4xl font-light tracking-tight">{rupees(p.price_inr * 100)}</span><span className="text-muted"> a month</span></p></div>
              <PlanFacts plan={p} />
              <div className="mt-auto pt-2">
                {mine && !stopped ? <p className="flex min-h-[46px] items-center font-medium text-accent-soft">Your plan</p>
                  : p.price_inr === 0 ? <p className="flex min-h-[46px] items-center text-muted">{now && now.plan.price_inr > 0 ? "Cancel your plan to go back to Free" : ""}</p>
                    : <button className={`btn large w-full ${p.id === "premium" ? "primary" : ""}`} disabled={!now?.payments_ready || !!buying || !!now?.planned} onClick={() => change.run(p)}>
                      {buying === p.id ? "Waiting for the payment" : stopped ? `Keep ${p.name}` : now && now.plan.position > p.position ? `Switch to ${p.name}` : `Get ${p.name}`}</button>}
              </div>
            </div>
          );
        })}
      </section>

      <section aria-labelledby="payments-title">
        <h2 id="payments-title" className="mb-2">Payments</h2>
        {now && !now.payments.length ? <p className="text-muted">There are no payments yet.</p> : now && (
          <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Date</th><th>Plan</th><th>Amount</th><th>Status</th><th>Reference</th></tr></thead>
            <tbody>{now.payments.map((p) => <tr key={p.id}><td className="num">{day(p.created_at)}</td><td>{plans.data?.find((x) => x.id === p.plan_id)?.name ?? ""}</td><td className="num">{rupees(p.amount_paise)}</td><td>{STATUS[p.status] ?? p.status}</td><td className="font-mono text-sm text-muted">{p.id}</td></tr>)}</tbody></table></div>
        )}
      </section>
    </main>
  );
}
