import { call, get, type Plan } from "../../lib/api";
import { dollars } from "../../lib/format";
import { toast } from "../../studio/util.js";
import { Field, formValues, Problem, useAction, useLoad } from "../../ui/parts";

type Row = Plan & { full_use_cost_usd: number };

function PlanForm({ plan, onSaved }: { plan: Row; onSaved: () => void }) {
  const save = useAction(async (v: Record<string, string>) => {
    const number = (key: string) => Number(v[key]), optional = (key: string) => (v[key] === "" ? null : Number(v[key]));
    await call("PUT", `/admin/plans/${plan.id}`, {
      ...(plan.id === "free" ? {} : { price_inr: number("price_inr") }), monthly_characters: number("monthly_characters"), max_characters: number("max_characters"), monthly_generations: optional("monthly_generations"),
      history_limit: optional("history_limit"), priority: number("priority"), downloads: "downloads" in v, all_voices: "all_voices" in v, premium_controls: "premium_controls" in v,
    });
    toast(`${plan.name} saved`); onSaved();
  });
  const id = (name: string) => `${plan.id}-${name}`;
  const check = (name: "downloads" | "all_voices" | "premium_controls", label: string) => <label className="flex gap-3"><input type="checkbox" name={name} defaultChecked={plan[name]} />{label}</label>;
  return (
    <form className="card grid content-start gap-5" onSubmit={(e) => save.run(formValues(e))}>
      <h2>{plan.name}</h2>{save.error && <Problem>{save.error}</Problem>}
      {plan.id !== "free" && <Field label="Price a month (₹)" id={id("price")} name="price_inr" type="number" min={1} defaultValue={plan.price_inr} required hint="A new price is for new subscriptions. Current subscribers keep theirs." />}
      <Field label="Characters a month" id={id("chars")} name="monthly_characters" type="number" min={0} defaultValue={plan.monthly_characters} required hint={`Costs you about ${dollars(plan.full_use_cost_usd)} when fully used`} />
      <Field label="Characters at a time" id={id("max")} name="max_characters" type="number" min={1} max={100000} defaultValue={plan.max_characters} required />
      <Field label="Recordings a month" id={id("gens")} name="monthly_generations" type="number" min={1} defaultValue={plan.monthly_generations ?? ""} hint="Leave empty for no limit" />
      <Field label="Recordings in the history" id={id("hist")} name="history_limit" type="number" min={1} defaultValue={plan.history_limit ?? ""} hint="Leave empty for all" />
      <Field label="Priority" id={id("prio")} name="priority" type="number" min={0} max={10} defaultValue={plan.priority} required hint="A higher number goes first" />
      <fieldset className="grid gap-2.5">{check("all_voices", "All voices")}{check("downloads", "MP3 downloads")}{check("premium_controls", "Similarity and style controls")}</fieldset>
      <button className="btn primary justify-self-start" disabled={save.busy}>Save {plan.name}</button>
    </form>
  );
}

export function Plans() {
  const { data, error, reload } = useLoad(() => get<{ plans: Row[] }>("/admin/plans"), "plans");
  if (error) return <Problem>{error}</Problem>;
  return <div className="grid gap-6 lg:grid-cols-3">{data?.plans.map((p) => <PlanForm key={p.id} plan={p} onSaved={reload} />)}</div>;
}
