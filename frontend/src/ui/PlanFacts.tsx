import { Check } from "lucide-react";
import type { Plan } from "../lib/api";
import { number } from "../lib/format";

/** Written from the plan's real settings, so the price list always matches what the server allows. */
export function planFacts(p: Plan): string[] {
  return [
    `${number(p.monthly_characters)} characters a month`,
    p.all_voices ? "All four voices" : "Selected voices",
    p.monthly_generations ? `${number(p.monthly_generations)} recordings a month` : "No limit on the number of recordings",
    `Up to ${number(p.max_characters)} characters at a time`,
    p.downloads ? "MP3 downloads" : "Listen online",
    p.history_limit ? `Your ${number(p.history_limit)} newest recordings` : "Full recording history",
    ...(p.premium_controls ? ["Similarity and style controls"] : []),
    ...(p.priority > 1 ? ["First in line when it's busy"] : []),
    "Subtitle editor",
  ];
}
export function PlanFacts({ plan }: { plan: Plan }) {
  return <ul className="grid gap-2.5">{planFacts(plan).map((f) => <li key={f} className="flex gap-2.5 text-muted"><Check size={18} className="mt-1 shrink-0 text-ink" strokeWidth={2} />{f}</li>)}</ul>;
}
