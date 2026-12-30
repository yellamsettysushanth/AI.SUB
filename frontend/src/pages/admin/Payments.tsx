import { useState } from "react";
import { get, type Payment } from "../../lib/api";
import { day, dayTime, rupees } from "../../lib/format";
import { Problem, useLoad } from "../../ui/parts";
import { Pager } from "./Pager";

type Subscription = { id: string; email: string; plan: string; price_inr: number; status: string; period_end: string | null; cancel_at_end: boolean; created_at: string };

export function Payments() {
  const [a, setA] = useState(0), [b, setB] = useState(0);
  const subs = useLoad(() => get<{ subscriptions: Subscription[]; total: number; page_size: number }>(`/admin/subscriptions?page=${a}`), `s${a}`);
  const pays = useLoad(() => get<{ payments: (Payment & { email: string })[]; total: number; page_size: number }>(`/admin/payments?page=${b}`), `p${b}`);
  return (
    <>
      <section className="grid gap-3"><h2>Subscriptions</h2>{subs.error && <Problem>{subs.error}</Problem>}
        {subs.data && !subs.data.total && <p className="text-muted">Nobody has subscribed yet.</p>}
        {subs.data && subs.data.total > 0 && <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>User</th><th>Plan</th><th>Price</th><th>Status</th><th>Paid until</th></tr></thead><tbody>
          {subs.data.subscriptions.map((s) => <tr key={s.id}><td>{s.email}</td><td>{s.plan}</td><td className="num">{rupees(s.price_inr * 100)}</td><td className="capitalize">{s.status}{s.cancel_at_end && s.status === "active" ? ", ends soon" : ""}</td><td className="num">{s.period_end ? day(s.period_end) : "Not started"}</td></tr>)}</tbody></table></div>}
        {subs.data && <Pager page={a} total={subs.data.total} size={subs.data.page_size} onPage={setA} />}</section>
      <section className="grid gap-3"><h2>Payments</h2>{pays.error && <Problem>{pays.error}</Problem>}
        {pays.data && !pays.data.total && <p className="text-muted">There are no payments yet.</p>}
        {pays.data && pays.data.total > 0 && <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Time</th><th>User</th><th>Plan</th><th>Amount</th><th>Status</th><th>Razorpay ID</th></tr></thead><tbody>
          {pays.data.payments.map((p) => <tr key={p.id}><td className="num whitespace-nowrap">{dayTime(p.created_at)}</td><td>{p.email}</td><td className="capitalize">{p.plan_id}</td><td className="num">{rupees(p.amount_paise)}</td><td className="capitalize">{p.status}</td><td className="font-mono text-sm text-muted">{p.id}</td></tr>)}</tbody></table></div>}
        {pays.data && <Pager page={b} total={pays.data.total} size={pays.data.page_size} onPage={setB} />}</section>
    </>
  );
}
