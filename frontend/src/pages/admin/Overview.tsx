import { useState } from "react";
import { call, get, type Setup } from "../../lib/api";
import { day, dayTime, dollars, number, rupees } from "../../lib/format";
import { toast } from "../../studio/util.js";
import { Field, formValues, Problem, useAction, useLoad } from "../../ui/parts";

type Day = { day: string; characters: number; recordings: number };
type Data = {
  totals: { users: number; subscribers: number; recordings: number; characters: number; provider_characters: number; revenue_paise: number; cost_usd: number };
  rate: number; model: string; days: Day[]; voices: { voice_id: string; recordings: number; characters: number }[];
  problems: { created_at: string; voice_name: string; error_detail: string | null; email: string }[];
  provider: { tier: string; used: number; limit: number; resets_at: number | null } | null; provider_error: string | null; missing: Record<keyof Setup, string[]>; app_url: string;
};

function Usage({ days }: { days: Day[] }) {
  const [at, setAt] = useState<number | null>(null), most = Math.max(...days.map((d) => d.characters)), shown = at === null ? null : days[at];
  const short = (d: string) => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(d));
  return (
    <section className="card">
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-2"><h2>Characters per day, last 30 days</h2>
        <p className="num text-muted" role="status">{shown ? `${short(shown.day)}: ${number(shown.characters)} characters, ${number(shown.recordings)} recordings` : `Highest: ${number(most)}`}</p></div>
      <div className="flex h-44 items-end border-b border-line-strong" onMouseLeave={() => setAt(null)}>
        {days.map((d, i) => (
          <div key={d.day} tabIndex={0} aria-label={`${short(d.day)}: ${number(d.characters)} characters`} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} className="flex h-full min-w-0 flex-1 items-end px-px">
            <div className={`w-full rounded-t-sm ${at === i ? "bg-ink" : "bg-accent"}`} style={{ height: d.characters ? `max(3px, ${(d.characters / most) * 100}%)` : 0 }} />
          </div>
        ))}
      </div>
      <div className="num mt-2 flex justify-between text-sm text-muted"><span>{short(days[0].day)}</span><span>{short(days[14].day)}</span><span>{short(days[29].day)}</span></div>
      <details className="mt-4"><summary className="link inline cursor-pointer">Show as a table</summary>
        <div className="max-h-72 overflow-auto"><table className="data-table num mt-2"><thead><tr><th>Day</th><th>Characters</th><th>Recordings</th></tr></thead><tbody>{[...days].reverse().map((d) => <tr key={d.day}><td>{short(d.day)}</td><td>{number(d.characters)}</td><td>{number(d.recordings)}</td></tr>)}</tbody></table></div></details>
    </section>
  );
}

export function Overview() {
  const { data, error, reload } = useLoad(() => get<Data>("/admin/overview"), "overview");
  const save = useAction(async (v: Record<string, string>) => { await call("PUT", "/admin/settings", { model: v.model.trim(), rate: Number(v.rate) }); toast("Saved"); reload(); });
  if (error) return <Problem>{error}</Problem>;
  if (!data) return <p className="text-muted" role="status">Loading</p>;
  const t = data.totals, missing = Object.values(data.missing).flat();
  return (
    <>
      {missing.length > 0 && <Problem><strong>Setup isn't finished.</strong> Add {missing.join(", ")} to the server's settings and restart. README.md explains each one.</Problem>}
      {data.provider_error && <Problem><strong>ElevenLabs reports a problem.</strong> {data.provider_error}</Problem>}
      <dl className="grid grid-cols-2 gap-x-8 gap-y-7 lg:grid-cols-4">
        {[["Users", number(t.users)], ["Paying now", number(t.subscribers)], ["Income this month", rupees(t.revenue_paise)], ["Estimated ElevenLabs cost", dollars(t.cost_usd)], ["Recordings this month", number(t.recordings)], ["Characters this month", number(t.characters)],
          ["ElevenLabs allowance", data.provider ? `${number(data.provider.used)} of ${number(data.provider.limit)}` : "Unknown"], ["Allowance renews", data.provider?.resets_at ? day(new Date(data.provider.resets_at * 1000).toISOString()) : "Unknown"]]
          .map(([label, value]) => <div key={label}><dt className="text-muted">{label}</dt><dd className="num mt-1 text-2xl">{value}</dd></div>)}
      </dl>
      <Usage days={data.days} />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <section className="card"><h2 className="mb-2">Voices this month</h2>
          {data.voices.length ? <table className="data-table num"><thead><tr><th>Voice</th><th>Recordings</th><th>Characters</th></tr></thead><tbody>{data.voices.map((v) => <tr key={v.voice_id}><td className="capitalize">{v.voice_id}</td><td>{number(v.recordings)}</td><td>{number(v.characters)}</td></tr>)}</tbody></table> : <p className="text-muted">There are no recordings this month.</p>}</section>
        <form className="card grid gap-5" onSubmit={(e) => save.run(formValues(e))} key={data.model + data.rate}>
          <h2>Speech model</h2>{save.error && <Problem>{save.error}</Problem>}
          <Field label="ElevenLabs model ID" name="model" defaultValue={data.model} required hint="Controls the page offers follow what this model supports" />
          <Field label="Your price for 1,000 characters, in US dollars" name="rate" type="number" step="0.001" min={0} max={100} defaultValue={data.rate} required hint="Used for the cost estimate only. Check it against your ElevenLabs plan." />
          <button className="btn primary justify-self-start" disabled={save.busy}>Save</button>
        </form>
      </div>
      <section><h2 className="mb-2">Recent failed recordings</h2>
        {data.problems.length ? <div className="overflow-x-auto"><table className="data-table"><thead><tr><th>Time</th><th>User</th><th>Voice</th><th>Reason</th></tr></thead><tbody>{data.problems.map((p, i) => <tr key={i}><td className="num whitespace-nowrap">{dayTime(p.created_at)}</td><td>{p.email}</td><td>{p.voice_name}</td><td className="text-muted">{p.error_detail}</td></tr>)}</tbody></table></div> : <p className="text-muted">No recording has failed.</p>}</section>
    </>
  );
}
